from datetime import UTC, date, datetime, timedelta
from itertools import combinations

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError

from app.db.models import Question, ReviewLog, Schedule, Term
from app.study import clock
from app.study.scheduling import rebuild_schedule
from app.study.wordbank import WordBank
from app.textnorm import word_key

NOON = datetime(2026, 12, 17, 20, tzinfo=UTC)  # noon in Los Angeles


@pytest.fixture
def at(monkeypatch):
    """Set the time."""

    def set_time(moment):
        monkeypatch.setattr(clock, "now", lambda: moment)

    set_time(NOON)
    return set_time


@pytest.fixture
def client(client, at):
    return client


def today(client):
    return client.get("/api/today").json()


def session(client):
    response = client.post("/api/sessions")
    assert response.status_code == 200
    return response.json()["questions"]


def answer(client, question, right=True, db=None, **body):
    """Answer a question, looking up the right answer in the database."""
    if not body:
        stored = db.get(Question, question["id"], populate_existing=True)
        if stored.mode == "type_word":
            word = db.get(Term, stored.term_id, populate_existing=True).word
            body = {"text": word if right else "nonsense"}
        else:
            hits = [o["term_id"] == stored.term_id for o in stored.options]
            body = {"choice": hits.index(right)}
    response = client.post("/api/answers", json={"question_id": question["id"], **body})
    assert response.status_code == 200, response.text
    return response.json()


def give_schedule(db, words, due, stability=10.0, last_review=None):
    for word in words:
        term = db.scalar(select(Term).where(Term.word == word)) if isinstance(word, str) else word
        db.add(
            Schedule(
                term_id=term.id, state=2, stability=stability, difficulty=5.0, due=due,
                last_review=last_review or due - timedelta(days=10),
            )
        )  # fmt: skip
    db.commit()


def seed_words(db, n, skip=0):
    return db.scalars(select(Term).order_by(Term.seed_order).offset(skip).limit(n)).all()


def typed_question(client, db, word):
    """Make `word` due and get its typed question."""
    give_schedule(db, [word], clock.day_start(date(2026, 12, 17)))
    client.patch("/api/settings", json={"new_words_per_day": 0})
    (question,) = session(client)
    assert question["mode"] == "type_word"
    return question


# --- Study days -----------------------------------------------------------


@pytest.mark.parametrize(
    ("moment", "day"),
    [
        (datetime(2026, 12, 18, 7, tzinfo=UTC), date(2026, 12, 17)),  # 11 p.m.
        (datetime(2026, 12, 18, 11, 59, tzinfo=UTC), date(2026, 12, 17)),  # 3:59 a.m.
        (datetime(2026, 12, 18, 12, tzinfo=UTC), date(2026, 12, 18)),  # 4 a.m.
        (datetime(2026, 7, 1, 10, 59, tzinfo=UTC), date(2026, 6, 30)),  # 3:59 a.m. in summer
    ],
)
def test_a_day_starts_at_4am_pacific(moment, day):
    assert clock.study_day(moment) == day
    assert clock.day_start(day) <= moment < clock.day_start(day + timedelta(days=1))


def test_a_review_at_11pm_counts_for_that_day(client, db, at):
    at(datetime(2026, 12, 18, 7, tzinfo=UTC))
    answer(client, session(client)[0], db=db)
    assert (today(client)["done"], today(client)["streak"]) == (1, 1)
    at(datetime(2026, 12, 18, 20, tzinfo=UTC))
    assert (today(client)["done"], today(client)["streak"]) == (0, 1)
    answer(client, session(client)[0], db=db)
    assert today(client)["streak"] == 2
    at(datetime(2026, 12, 20, 20, tzinfo=UTC))
    assert today(client)["streak"] == 0


# --- A day of study -------------------------------------------------------


def test_the_browser_never_gets_the_answer(client, db):
    give_schedule(db, seed_words(db, 3), clock.day_start(date(2026, 12, 17)))
    for question in session(client):
        assert set(question) == {"id", "mode", "prompt", "pos", "options", "sentence"}
        assert all(isinstance(option, str) for option in question["options"])


def test_a_first_day(client, db):
    assert today(client) == {
        "due": 0, "new": 10, "done": 0, "postponed": 0, "new_words_paused": False,
        "due_tomorrow": 0, "streak": 0, "unsorted": 1773,
    }  # fmt: skip
    questions = session(client)
    assert len(questions) == 10
    for i, question in enumerate(questions):
        feedback = answer(client, question, right=i > 1, db=db)
        assert feedback["result"] == ("correct" if i > 1 else "wrong")
        assert feedback["term"]["senses"]
        # Missed: due again tomorrow, and asked again now. Right: due in two days.
        assert feedback["next_review"] == ("2026-12-19" if i > 1 else "2026-12-18")
        assert (feedback["again"] is None) == (i > 1)
    after = today(client)
    assert (after["due"], after["new"], after["done"], after["due_tomorrow"]) == (0, 0, 10, 2)
    assert session(client) == []


def test_only_the_first_answer_of_the_day_moves_the_schedule(client, db):
    question = session(client)[0]
    missed = answer(client, question, right=False, db=db)
    retry = answer(client, missed["again"], db=db)
    assert retry["result"] == "correct"
    assert retry["next_review"] == missed["next_review"] == "2026-12-18"
    logs = db.scalars(select(ReviewLog).order_by(ReviewLog.id)).all()
    assert [(log.rating, log.changed_schedule) for log in logs] == [(1, True), (3, False)]


def test_a_session_started_again_leaves_out_what_is_done(client, db):
    first = session(client)
    answer(client, first[0], db=db)
    assert len(session(client)) == 9


def test_sending_an_answer_twice_records_it_once(client, db):
    question = session(client)[0]
    first = answer(client, question, right=False, db=db)
    second = answer(client, question, right=True, db=db)
    assert (second["result"], second["answer_id"]) == ("wrong", first["answer_id"])
    assert db.scalar(select(func.count()).select_from(ReviewLog)) == 1


def test_dont_know_is_a_miss(client, db):
    feedback = client.post("/api/answers", json={"question_id": session(client)[0]["id"]}).json()
    assert (feedback["result"], feedback["confused_with"]) == ("wrong", None)


def test_a_wrong_choice_says_which_word_it_was(client, db):
    question = session(client)[0]
    feedback = answer(client, question, right=False, db=db)
    stored = db.get(Question, question["id"])
    picked = next(o for o in stored.options if o["term_id"] != stored.term_id)
    other = db.get(Term, picked["term_id"])
    assert feedback["confused_with"]["word"] == other.word
    assert stored.options[feedback["right_choice"]]["term_id"] == stored.term_id


def test_suspended_words_are_left_out(client, db):
    give_schedule(db, ["libel"], clock.day_start(date(2026, 12, 17)))
    libel = db.scalar(select(Term).where(Term.word == "libel"))
    client.patch(f"/api/terms/{libel.id}", json={"suspended": True})
    slander = db.scalar(select(Term).where(Term.word == "slander"))
    client.patch(f"/api/terms/{slander.id}", json={"suspended": True})
    assert today(client)["due"] == 0
    asked = {db.get(Question, q["id"]).term_id for q in session(client)}
    assert len(asked) == 10
    assert not asked & {libel.id, slander.id}


def test_added_words_go_first(client, db):
    body = {"sense": {"pos": "noun", "definition": "a holder for a hot cup"}}
    for word in ("zarf", "quire"):
        client.post("/api/terms", json={"word": word, **body})
    late = db.scalar(select(Term).order_by(Term.seed_order.desc().nulls_last()))
    assert client.post(f"/api/terms/{late.id}/add-again").json()["moved_to_front"]
    client.patch("/api/settings", json={"new_words_per_day": 3})
    asked = {db.get(Question, q["id"]).term_id for q in session(client)}
    words = set(db.scalars(select(Term.word).where(Term.id.in_(asked))))
    assert words == {"zarf", "quire", late.word}


# --- After missed days ----------------------------------------------------


def test_missed_days_never_go_over_the_cap(client, db, at):
    for n in range(8):
        due = clock.day_start(date(2026, 12, 10) + timedelta(days=n))
        give_schedule(db, seed_words(db, 30, skip=30 * n), due)
    counts = today(client)
    assert (counts["due"], counts["new"], counts["postponed"]) == (100, 0, 140)
    assert counts["new_words_paused"]
    questions = session(client)
    assert len(questions) == 100
    # The words that have waited longest come first.
    asked = {db.get(Question, q["id"]).term_id for q in questions}
    assert {t.id for t in seed_words(db, 90)} <= asked

    for question in questions[:60]:
        answer(client, question, db=db)
    assert len(session(client)) == 40
    for question in questions[60:]:
        answer(client, question, db=db)
    done = today(client)
    assert (done["due"], done["new"], done["done"], done["postponed"]) == (0, 0, 100, 140)
    assert session(client) == []

    at(NOON + timedelta(days=1))
    assert len(session(client)) == 100


def test_new_words_fill_only_the_room_that_is_left(client, db):
    give_schedule(db, seed_words(db, 95), clock.day_start(date(2026, 12, 17)))
    counts = today(client)
    assert (counts["due"], counts["new"], counts["new_words_paused"]) == (95, 5, False)


# --- The Study screen -----------------------------------------------------


def study(client, **body):
    response = client.post("/api/sessions", json=body)
    assert response.status_code == 200, response.text
    return response.json()["questions"]


def term_ids(db, questions):
    return [db.get(Question, q["id"]).term_id for q in questions]


def test_study_pulls_the_number_you_ask_for(client, db):
    ids = term_ids(db, study(client, count=25))
    assert len(ids) == len(set(ids)) == 25
    assert today(client)["new"] == 10  # only answers count, not pulling words
    for bad in ({"count": 0}, {"count": 6000}, {}):
        assert client.post("/api/sessions", json=bad).status_code == 422


def test_study_can_pull_every_word(client, db):
    client.patch(f"/api/terms/{seed_words(db, 1)[0].id}", json={"suspended": True})
    assert len(set(term_ids(db, study(client, count=5000)))) == 1772


def test_study_works_through_the_whole_list(client, db, at):
    """No word comes up twice before every word has come up once."""
    deck = client.get("/api/decks").json()[15]
    assert deck["words"] == 34
    seen = []
    for n in range(3):
        at(NOON + timedelta(minutes=n))
        questions = study(client, count=15, deck_id=deck["id"])
        seen.append(term_ids(db, questions))
        for question in questions:
            answer(client, question, db=db)
    assert len(set(seen[0] + seen[1])) == 30
    assert len(set(sum(seen, []))) == 34
    assert set(seen[2]) & set(seen[0])  # then the ones answered longest ago
    assert not set(seen[2]) & set(seen[1])


def test_new_words_from_study_count_as_started(client, db):
    for question in study(client, count=6):
        answer(client, question, db=db)
    counts = today(client)
    assert (counts["new"], counts["done"], counts["streak"]) == (4, 6, 1)


def test_extra_study_does_not_use_up_the_daily_limit(client, db):
    give_schedule(db, seed_words(db, 12), clock.day_start(date(2026, 12, 17)))
    client.patch("/api/settings", json={"session_cap": 12, "new_words_per_day": 0})
    deck = next(d for d in client.get("/api/decks").json() if d["name"] == "New Words IX")
    for question in study(client, count=10, deck_id=deck["id"]):
        answer(client, question, db=db)
    assert (today(client)["due"], today(client)["postponed"]) == (12, 0)


def only(db, term):
    """Suspend every other word, so a session can only pull this one."""
    db.execute(update(Term).where(Term.id != term.id).values(suspended=True))
    db.commit()


@pytest.fixture
def not_due(client, db):
    """A question from the Study screen about a word that isn't due for days."""
    term = db.scalar(select(Term).where(Term.word == "libel"))
    for days_ago in (3, 1):
        db.add(
            ReviewLog(
                term_id=term.id, sense_id=term.senses[0].id, mode="choose_meaning", prompt="",
                answer="", correct=True, rating=3, changed_schedule=True,
                answered_at=NOON - timedelta(days=days_ago),
            )
        )  # fmt: skip
    db.flush()
    rebuild_schedule(db, term)
    only(db, term)
    due = find_term(client, term.id)["due"]
    assert due > "2026-12-21"
    (question,) = study(client, count=5)
    return term.id, question, due


def test_a_right_practice_answer_never_moves_the_review(client, db, not_due):
    term_id, question, due = not_due
    before = schedule_of(db, "libel")
    assert answer(client, question, db=db)["result"] == "correct"
    assert find_term(client, term_id)["due"] == due
    assert schedule_of(db, "libel") == before
    log = db.scalars(select(ReviewLog).order_by(ReviewLog.id.desc())).first()
    assert (log.changed_schedule, log.source) == (False, "study")


def test_a_practice_miss_brings_the_word_back_tomorrow(client, db, not_due):
    term_id, question, due = not_due
    before = schedule_of(db, "libel")
    missed = answer(client, question, right=False, db=db)
    assert missed["next_review"] == "2026-12-18"
    assert missed["again"]
    # How well it's known is only judged by tomorrow's answer.
    assert schedule_of(db, "libel") == before
    # Getting the second try right doesn't push it back out.
    assert answer(client, missed["again"], db=db)["next_review"] == "2026-12-18"

    client.post(f"/api/answers/{missed['answer_id']}/override")
    assert find_term(client, term_id)["due"] == due


def test_study_can_check_a_known_word_early(client, db):
    term_id = sort_one(client)
    only(db, db.get(Term, term_id))
    (question,) = study(client, count=10)
    assert question["mode"] == "type_word"
    answer(client, question, db=db)
    assert find_term(client, term_id)["strength"] == "medium"


@pytest.mark.parametrize("mode", ["choose_meaning", "choose_word", "type_word", "choose_synonym"])
def test_study_can_ask_one_kind_of_question(client, db, mode):
    questions = study(client, count=30, mode=mode)
    assert len(questions) == 30
    assert {q["mode"] for q in questions} == {mode}
    assert all(bool(q["sentence"]) == (mode == "type_word") for q in questions)
    missed = answer(client, questions[0], right=False, db=db)
    assert missed["again"]["mode"] == mode
    if mode != "type_word":
        assert missed["confused_with"]["definition"]


def test_synonym_questions_cover_every_word_that_has_one(client, db):
    assert len(study(client, count=5000, mode="choose_synonym")) > 1300


# --- Matching -------------------------------------------------------------


def boards(client, **body):
    response = client.post("/api/sessions", json={"mode": "match", **body})
    assert response.status_code == 200, response.text
    return response.json()["boards"]


def right_choice(db, word):
    question = db.get(Question, word["id"], populate_existing=True)
    return [o["term_id"] for o in question.options].index(question.term_id)


def pair(client, word, choice):
    body = {"question_id": word["id"], "choice": choice}
    return client.post("/api/matches", json=body).json()["correct"]


@pytest.mark.parametrize("pairs", [4, 6, 10])
def test_matching_boards(client, db, pairs):
    """Full boards, where each meaning fits exactly one word."""
    found = boards(client, count=40, pairs=pairs)
    assert [len(b["words"]) for b in found] == [pairs] * -(-40 // pairs)
    words = [w["word"] for b in found for w in b["words"]]
    assert len(set(words)) == len(words)
    bank = WordBank(db)
    for board in found:
        assert len(board["meanings"]) == pairs
        assert set(board["words"][0]) == {"id", "word"}
        assert sorted(right_choice(db, w) for w in board["words"]) == list(range(pairs))
        entries = [bank.by_key[word_key(w["word"])] for w in board["words"]]
        assert all(bank.clearly_different(a, b) for a, b in combinations(entries, 2))


def test_matching_the_whole_list_or_a_small_deck(client, db):
    assert sum(len(b["words"]) for b in boards(client, count=1773, pairs=10)) > 1700
    deck = next(d for d in client.get("/api/decks").json() if d["words"] == 34)
    found = boards(client, count=34, deck_id=deck["id"])
    assert 24 <= sum(len(b["words"]) for b in found) <= 34
    too_many = {"count": 5, "mode": "match", "pairs": 11}
    assert client.post("/api/sessions", json=too_many).status_code == 422


def test_matching_records_the_first_try_and_never_sets_a_schedule(client, db):
    (board,) = boards(client, count=6)
    first, second, *_ = board["words"]
    right = right_choice(db, first)
    assert not pair(client, first, (right + 1) % 6)
    assert pair(client, first, right)
    assert pair(client, second, right_choice(db, second))
    logs = db.scalars(select(ReviewLog).order_by(ReviewLog.id)).all()
    assert [(log.mode, log.correct, log.changed_schedule) for log in logs] == [
        ("match", False, False), ("match", True, False),
    ]  # fmt: skip
    assert db.scalar(select(func.count()).select_from(Schedule)) == 0
    assert today(client)["new"] == 10


def test_a_matching_miss_brings_a_studied_word_back_tomorrow(client, db, not_due):
    term_id, _, due = not_due
    others = ("snafu", "stodgy", "ballast")
    db.execute(update(Term).where(Term.word.in_(others)).values(suspended=False))
    db.commit()

    def find_libel():
        (board,) = boards(client, count=4, pairs=4)
        return next(w for w in board["words"] if w["word"] == "libel")

    word = find_libel()
    assert pair(client, word, right_choice(db, word))
    assert find_term(client, term_id)["due"] == due
    word = find_libel()
    assert not pair(client, word, (right_choice(db, word) + 1) % 4)
    assert find_term(client, term_id)["due"].startswith("2026-12-18")


def test_pairs_and_answers_use_their_own_endpoints(client, db):
    (board,) = boards(client, count=4, pairs=4)
    body = {"question_id": board["words"][0]["id"], "choice": 0}
    assert client.post("/api/answers", json=body).status_code == 422
    body = {"question_id": study(client, count=1)[0]["id"], "choice": 0}
    assert client.post("/api/matches", json=body).status_code == 422


# --- Typed answers --------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "typed", "result", "rating"),
    [
        ("obdurate", "obdurate", "correct", 3),
        ("obdurate", "  OBDURATE ", "correct", 3),
        ("obdurate", "óbdurate", "correct", 3),
        ("obdurate", "obdurat", "correct", 2),  # one typo
        ("obdurate", "obudrate", "correct", 2),  # two letters swapped
        ("obdurate", "obdurately", "correct", 2),  # another form
        ("obdurate", "obdrut", "wrong", 1),  # more than one typo
        ("libel", "libal", "wrong", 1),  # too short to forgive a typo
        ("libel", "candor", "wrong", 1),
        ("Luddite", "luddite", "correct", 3),
        ("ad hoc", "Ad  Hoc", "correct", 3),
    ],
)
def test_typed_grading(client, db, word, typed, result, rating):
    question = typed_question(client, db, word)
    assert answer(client, question, text=typed)["result"] == result
    assert db.scalar(select(ReviewLog)).rating == rating


def test_a_typo_that_spells_another_word_on_the_list_is_wrong(client, db):
    sense = {"pos": "adjective", "definition": "for a test"}
    for word in ("contend", "content"):
        client.post("/api/terms", json={"word": word, "sense": sense})
    feedback = answer(client, typed_question(client, db, "contend"), text="content")
    assert feedback["result"] == "wrong"
    assert feedback["confused_with"]["word"] == "content"


def test_the_form_in_the_sentence_is_as_right_as_the_word(client, db):
    question = typed_question(client, db, "thrifty")
    assert question["prompt"] == "careful not to waste money"
    assert question["sentence"].startswith("He was economical, spending his money ____ and on")
    assert answer(client, question, text="thriftily")["result"] == "correct"
    assert db.scalar(select(ReviewLog)).rating == 3


def test_strong_words_are_typed_from_the_definition_alone(client, db):
    give_schedule(db, ["thrifty"], clock.day_start(date(2026, 12, 17)), stability=60)
    only(db, db.scalar(select(Term).where(Term.word == "thrifty")))
    (question,) = study(client, count=1, mode="type_word")
    assert (question["prompt"], question["sentence"]) == ("careful not to waste money", None)


@pytest.mark.parametrize("typed", ["calumny", "Defamation", "slander"])
def test_a_synonym_gets_another_try_without_penalty(client, db, typed):
    question = typed_question(client, db, "libel")
    reply = answer(client, question, text=typed)
    assert reply["result"] == "near_miss"
    assert "libel" not in str(reply)
    assert db.scalar(select(func.count()).select_from(ReviewLog)) == 0
    assert answer(client, question, text="libel")["result"] == "correct"
    assert db.scalar(select(ReviewLog)).rating == 3


def test_a_hint_makes_a_right_answer_hard(client, db):
    question = typed_question(client, db, "libel")
    hint = client.post(f"/api/questions/{question['id']}/hint").json()
    assert hint == {"first_letter": "l", "letters": 5}
    answer(client, question, text="libel")
    assert db.scalar(select(ReviewLog)).rating == 2


def test_words_that_get_mixed_up_are_offered_together(client, db):
    feedback = answer(client, typed_question(client, db, "libel"), text="modicum")
    assert feedback["again"]["mode"] == "type_word"
    db.expire_all()
    libel = db.scalar(select(Term).where(Term.word == "libel"))
    assert libel.schedule.stability < 7
    libel.schedule.due = clock.day_start(date(2026, 12, 17))
    db.commit()
    (question,) = session(client)
    texts = [(o["text"], o["term_id"]) for o in db.get(Question, question["id"]).options]
    modicum = db.scalar(select(Term).where(Term.word == "modicum"))
    assert modicum.id in [term_id for _, term_id in texts]


# --- Correcting a grade ---------------------------------------------------


def schedule_of(db, word):
    db.expire_all()
    s = db.scalar(select(Schedule).join(Term).where(Term.word == word))
    return s.stability, s.difficulty


def test_i_was_right_redoes_the_schedule(client, db, at):
    question = typed_question(client, db, "libel")
    wrong = answer(client, question, text="nonsense")
    assert wrong["next_review"] == "2026-12-18"
    after_miss = schedule_of(db, "libel")

    url = f"/api/answers/{wrong['answer_id']}/override"
    fixed = client.post(url).json()
    assert fixed["next_review"] > "2026-12-18"
    assert schedule_of(db, "libel") != after_miss
    assert client.post(url).json() == fixed  # a second tap changes nothing
    logs = db.scalars(select(ReviewLog).order_by(ReviewLog.id)).all()
    assert [(log.correct, log.rating, log.overrides_id) for log in logs] == [
        (False, 1, None), (True, 3, logs[0].id),
    ]  # fmt: skip
    assert today(client)["done"] == 1


def test_a_corrected_grade_matches_a_right_answer(client, db, at):
    """Same schedule as if it had been graded right, even after later reviews."""
    client.patch("/api/settings", json={"new_words_per_day": 2})
    questions = session(client)
    ids = [db.get(Question, q["id"]).term_id for q in questions]
    answer(client, questions[0], right=True, db=db)
    wrong = answer(client, questions[1], right=False, db=db)
    client.post(f"/api/answers/{wrong['answer_id']}/override")
    client.patch("/api/settings", json={"new_words_per_day": 0})
    at(NOON + timedelta(days=3))
    for question in session(client):
        answer(client, question, db=db)
    db.expire_all()
    a, b = (db.get(Schedule, term_id) for term_id in ids)
    assert (a.stability, a.difficulty) == (b.stability, b.difficulty)
    assert a.stability > 2.4


def test_right_answers_cannot_be_overridden(client, db):
    right = answer(client, session(client)[0], db=db)
    assert client.post(f"/api/answers/{right['answer_id']}/override").status_code == 400


@pytest.mark.parametrize(
    "change", ["UPDATE review_log SET correct = true", "DELETE FROM review_log"]
)
def test_the_review_log_is_append_only(client, db, change):
    answer(client, session(client)[0], right=False, db=db)
    with pytest.raises(DBAPIError, match="append-only"):
        db.connection().exec_driver_sql(change)
    db.rollback()


# --- Quick sort -----------------------------------------------------------


def test_quick_sort(client, db, at):
    batch = client.get("/api/triage").json()
    assert (batch["remaining"], len(batch["words"])) == (1773, 50)
    assert batch["words"][0]["word"] == "libel"
    choices = [{"term_id": w["id"], "known": i < 28} for i, w in enumerate(batch["words"])]
    following = client.post("/api/triage", json={"choices": choices}).json()
    assert following["remaining"] == 1723
    assert not {w["id"] for w in following["words"]} & {w["id"] for w in batch["words"]}

    # 28 known words: two checks on each of the next 14 days.
    per_day = db.execute(select(Schedule.due, func.count()).group_by(Schedule.due)).all()
    assert sorted((clock.study_day(due), n) for due, n in per_day) == [
        (date(2026, 12, 18) + timedelta(days=n), 2) for n in range(14)
    ]
    assert find_term(client, batch["words"][0]["id"])["strength"] == "unchecked"
    # Words to learn keep their place in line.
    asked = {db.get(Question, q["id"]).term_id for q in session(client)}
    assert asked == {w["id"] for w in batch["words"][28:38]}


def find_term(client, term_id):
    return client.get(f"/api/terms/{term_id}").json()


def sort_one(client, known=True):
    word = client.get("/api/triage", params={"limit": 1}).json()["words"][0]
    client.post("/api/triage", json={"choices": [{"term_id": word["id"], "known": known}]})
    return word["id"]


@pytest.mark.parametrize("right", [True, False])
def test_a_known_word_gets_a_typed_check(client, db, at, right):
    term_id = sort_one(client)
    client.patch("/api/settings", json={"new_words_per_day": 0})
    at(NOON + timedelta(days=1))
    (question,) = session(client)
    assert question["mode"] == "type_word"
    feedback = answer(client, question, right=right, db=db)
    strength = find_term(client, term_id)["strength"]
    if right:
        assert strength == "medium"
        assert feedback["next_review"] >= "2026-12-30"
    else:
        # Not known after all, so it starts over and comes back the next day.
        assert (strength, feedback["next_review"]) == ("weak", "2026-12-19")


def test_a_sort_can_be_taken_back_until_the_check(client, db, at):
    term_id = sort_one(client)
    undo = {"choices": [{"term_id": term_id, "known": None}]}
    assert client.post("/api/triage", json=undo).json()["remaining"] == 1773
    assert find_term(client, term_id)["strength"] == "new"

    sort_one(client)
    client.patch("/api/settings", json={"new_words_per_day": 0})
    at(NOON + timedelta(days=1))
    answer(client, session(client)[0], db=db)
    assert client.post("/api/triage", json=undo).json()["remaining"] == 1772
    assert find_term(client, term_id)["strength"] == "medium"


def test_adding_a_known_word_again_means_learning_it(client, db):
    term_id = sort_one(client)
    assert client.post(f"/api/terms/{term_id}/add-again").json()["moved_to_front"]
    assert find_term(client, term_id)["strength"] == "new"


# --- Settings -------------------------------------------------------------


def test_settings(client):
    assert client.get("/api/settings").json() == {
        "new_words_per_day": 10, "recall_target": 0.9, "session_cap": 100, "pairs_per_match": 6,
    }  # fmt: skip
    assert client.patch("/api/settings", json={"new_words_per_day": 20}).status_code == 200
    assert today(client)["new"] == 20
    for bad in ({"recall_target": 1}, {"session_cap": 0}, {"pairs_per_match": 3}, {"x": 1}):
        assert client.patch("/api/settings", json=bad).status_code == 422


# --- Upgrading ------------------------------------------------------------


def test_a_phase_1_database_is_upgraded(client, db):
    from app.db.engine import create_all_tables

    client.post("/api/terms", json={"word": "zarf", "sense": {"pos": "noun", "definition": "x"}})
    db.connection().exec_driver_sql(
        """
        DROP TABLE question;
        DROP TRIGGER review_log_append_only ON review_log;
        ALTER TABLE term DROP queued_at, DROP triage, DROP triaged_at, DROP corrected,
            DROP standardized;
        ALTER TABLE review_log DROP hint_used, DROP confused_with_id, DROP overrides_id,
            DROP source;
        ALTER TABLE sense DROP sentence_offered;
        """
    )
    db.commit()
    create_all_tables()
    create_all_tables()
    assert len(session(client)) == 10
    zarf = db.scalar(select(Term).where(Term.word == "zarf"))
    assert zarf.queued_at == zarf.created_at
