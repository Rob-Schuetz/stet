from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db.models import ReviewLog, Schedule, StudySettings, Term
from app.study import clock
from app.study.forecast import forecast
from app.study.scheduling import rebuild_schedule
from app.study.today import plan_today

NOON = datetime(2026, 12, 17, 20, tzinfo=UTC)  # noon in Los Angeles
TODAY = date(2026, 12, 17)


@pytest.fixture(autouse=True)
def at_noon(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOON)


def seed_words(db, n, skip=0):
    return db.scalars(select(Term).order_by(Term.seed_order).offset(skip).limit(n)).all()


def log(db, term, days_ago, correct=True, counts=True, corrected=False, mode="type_word", hours=0):
    row = dict(term_id=term.id, mode=mode, prompt="", answer="", changed_schedule=counts)
    moment = NOON - timedelta(days=days_ago) + timedelta(hours=hours)
    entry = ReviewLog(**row, correct=correct, rating=3 if correct else 1, answered_at=moment)
    db.add(entry)
    db.flush()
    if corrected:
        db.add(ReviewLog(**row, correct=True, rating=3, answered_at=moment, overrides_id=entry.id))
    db.commit()


def give_schedule(db, terms, due_in, stability=10.0, checked=True):
    due = clock.day_start(TODAY + timedelta(days=due_in))
    for term in terms:
        db.add(
            Schedule(
                term_id=term.id, state=2, stability=stability, difficulty=5.0, due=due,
                last_review=due - timedelta(days=10) if checked else None,
            )
        )  # fmt: skip
    db.commit()


def stats(client):
    response = client.get("/api/stats")
    assert response.status_code == 200
    return response.json()


# --- What you've done -----------------------------------------------------


def test_a_fresh_start(client):
    result = stats(client)
    assert result["words"] == {
        "new": 1773, "unchecked": 0, "weak": 0, "medium": 0, "strong": 0, "suspended": 0,
    }  # fmt: skip
    assert result["recall"] == {"days": 30, "remembered": 0, "asked": 0, "target": 0.9}
    assert result["most_missed"] == []


def test_words_by_strength(client, db):
    words = seed_words(db, 15)
    give_schedule(db, words[:1], 1, stability=2)
    give_schedule(db, words[1:3], 1, stability=7)
    give_schedule(db, words[3:6], 1, stability=31)
    give_schedule(db, words[6:10], 1, stability=14, checked=False)
    for term in (words[0], words[14]):
        client.patch(f"/api/terms/{term.id}", json={"suspended": True})
    assert stats(client)["words"] == {
        "new": 1762, "unchecked": 4, "weak": 0, "medium": 2, "strong": 3, "suspended": 2,
    }  # fmt: skip


def test_recall_counts_only_words_that_came_back(client, db):
    a, b, c = seed_words(db, 3)
    log(db, a, 40)  # first time: says nothing about memory
    log(db, a, 35, correct=False)  # too long ago
    log(db, a, 20)
    log(db, a, 10, correct=False)
    log(db, b, 20, correct=False)
    log(db, b, 19, correct=False, corrected=True)  # "I was right"
    log(db, b, 18, correct=False, counts=False)  # practice
    log(db, c, 5)
    recall = stats(client)["recall"]
    assert (recall["remembered"], recall["asked"]) == (2, 3)


def test_words_missed_most(client, db):
    often, twice, once, corrected, suspended = seed_words(db, 5)
    for days_ago in (9, 8, 7):
        log(db, often, days_ago, correct=False)
        log(db, suspended, days_ago, correct=False)
    log(db, often, 6)
    log(db, twice, 5, correct=False)
    log(db, twice, 5, correct=False, counts=False, hours=1)
    log(db, twice, 5, counts=False, hours=2)
    log(db, twice, 4, correct=False, counts=False)
    # All one study day: from noon to 3 a.m.
    for hours in (0, 10, 15):
        log(db, once, 3, correct=False, counts=hours == 0, hours=hours)
    for days_ago in (3, 2, 1):
        log(db, corrected, days_ago, correct=False, corrected=True)
    client.patch(f"/api/terms/{suspended.id}", json={"suspended": True})
    missed = stats(client)["most_missed"]
    assert [(m["word"], m["days_missed"], m["days_studied"]) for m in missed] == [
        (often.word, 3, 4),
        (twice.word, 2, 2),
    ]
    assert missed[0]["definition"] == often.senses[0].definition


# --- Forecast -------------------------------------------------------------


def test_forecast_of_a_fresh_start(client):
    days = stats(client)["forecast"]
    assert [day["day"] for day in days] == [f"{TODAY + timedelta(days=n)}" for n in range(1, 31)]
    assert all(day["new"] == 10 for day in days)
    assert days[0]["reviews"] < days[-1]["reviews"]


def test_forecast_follows_the_schedule(client, db):
    client.patch("/api/settings", json={"new_words_per_day": 0})
    words = seed_words(db, 30)
    give_schedule(db, words[:20], 5, stability=300)
    give_schedule(db, words[20:27], 8, stability=14, checked=False)
    give_schedule(db, words[27:], 3)
    for term in words[27:]:
        client.patch(f"/api/terms/{term.id}", json={"suspended": True})
    days = stats(client)["forecast"]
    assert [day["reviews"] for day in days[:5]] == [0, 0, 0, 0, 20]
    # The seven checks, and perhaps a word or two that was missed.
    assert 7 <= days[7]["reviews"] <= 12
    assert all(day["new"] == 0 for day in days)


def test_forecast_keeps_to_the_daily_limit(client, db):
    client.patch("/api/settings", json={"session_cap": 50})
    give_schedule(db, seed_words(db, 300), 1)
    days = stats(client)["forecast"]
    assert [(day["reviews"], day["new"]) for day in days[:5]] == [(50, 0)] * 5
    assert all(day["reviews"] + day["new"] <= 50 for day in days)


def test_forecast_runs_out_of_new_words(client, db):
    client.patch("/api/settings", json={"new_words_per_day": 10})
    give_schedule(db, seed_words(db, 1738), 400, stability=400)
    # 35 new words: 10 today, then 10, 10 and 5.
    assert [day["new"] for day in stats(client)["forecast"][:5]] == [10, 10, 5, 0, 0]


def test_forecast_repeats_and_changes_nothing(client, db):
    give_schedule(db, seed_words(db, 50), 2)
    before = db.scalars(select(Schedule.due).order_by(Schedule.term_id)).all()
    assert stats(client)["forecast"] == stats(client)["forecast"]
    db.expire_all()
    assert db.scalars(select(Schedule.due).order_by(Schedule.term_id)).all() == before


def test_forecast_matches_how_the_weeks_then_go(db):
    """Play 60 days through the real daily review, and compare the last 30 with
    what was forecast for them."""
    import random

    from fsrs import Card, State

    from app.study.scheduling import at_midnight, fsrs_scheduler

    random.seed(4)
    db.get_one(StudySettings, 1).new_words_per_day = 5
    scheduler = fsrs_scheduler(0.9)
    predicted, actual = [], []
    for n in range(61):
        moment = NOON + timedelta(days=n)
        if n == 30:
            predicted = forecast(db, moment)
        plan = plan_today(db, moment)
        if n > 30:
            actual.append(len(plan.reviews) + len(plan.new))
        for term in plan.reviews + plan.new:
            chance = 0.5
            if term.schedule:
                card = Card(
                    state=State.Review,
                    stability=term.schedule.stability,
                    difficulty=term.schedule.difficulty,
                    last_review=at_midnight(clock.study_day(term.schedule.last_review)),
                )
                today = at_midnight(clock.study_day(moment))
                chance = scheduler.get_card_retrievability(card, today)
            right = random.random() < chance
            db.add(
                ReviewLog(
                    term_id=term.id, mode="type_word", prompt="", answer="", correct=right,
                    rating=3 if right else 1, changed_schedule=True, answered_at=moment,
                )
            )  # fmt: skip
            db.flush()
            rebuild_schedule(db, term)
        db.commit()
    total = sum(day.reviews + day.new for day in predicted)
    assert total == pytest.approx(sum(actual), rel=0.15)


# --- Backups --------------------------------------------------------------


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "backup_dir", tmp_path)
    return tmp_path


def backups(client):
    return client.get("/api/backups").json()


def test_backups_are_listed(client, folder):
    assert backups(client) == {"last": None, "kept": 0, "overdue": False}
    for name in ("stet-2026-12-16.dump", "stet-2026-12-17.dump", "unfinished.part", "mine.dump"):
        (folder / name).touch()
    assert backups(client) == {"last": "2026-12-17", "kept": 2, "overdue": False}


def test_a_missing_backup_folder_is_not_an_error(client, monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "backup_dir", tmp_path / "missing")
    assert backups(client)["last"] is None


@pytest.mark.parametrize(
    ("last", "answered_days_ago", "overdue"),
    [
        (None, 0, False),  # the first backup may still be on its way
        (None, 1, False),
        (None, 2, True),
        ("2026-12-15", 2, True),
        ("2026-12-16", 2, False),
        ("2026-12-01", 20, False),  # nothing new since, so nothing to lose
        ("2026-12-01", 3, True),
    ],
)
def test_backups_are_overdue_once_answers_go_unsaved(
    client, db, folder, last, answered_days_ago, overdue
):
    log(db, seed_words(db, 1)[0], answered_days_ago)
    if last:
        (folder / f"stet-{last}.dump").touch()
    assert backups(client)["overdue"] is overdue
