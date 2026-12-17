import json
import shutil
from datetime import UTC, datetime
from typing import get_args

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update

from app.claude import PartOfSpeech
from app.config import get_settings
from app.db.models import Base, Deck, ReviewLog, Schedule, Sense, StudySettings, Term, TermDeck
from app.main import app
from app.seeding.seed import SeedResult, seed_database
from app.study.wordforms import BLANK, blank_sentence, hide_word
from app.tests.conftest import empty_database

LOADED = SeedResult(
    decks=36,
    terms=1773,
    senses=1862,
    cards=1793,
    generated_sentences=788,
    corrected=30,
    standardized=1773,
)
# 23 repeats merged and 110 common meanings added.
MEANINGS = 1862 - 23 + 110


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def snapshot(db):
    """Every row of every table, as text."""
    db.expire_all()
    return {
        table.name: sorted(db.scalars(text(f"SELECT t::text FROM {table.name} t")))
        for table in Base.metadata.sorted_tables
    }


def test_loads_every_word(empty_db):
    assert seed_database(empty_db) == LOADED
    assert count(empty_db, Term) == 1773
    assert count(empty_db, Sense) == MEANINGS
    assert count(empty_db, TermDeck) == 1793
    assert count(empty_db, Deck) == 36


def word_file(name):
    return json.loads((get_settings().seed_dir / name).read_text(encoding="utf-8"))


def test_database_matches_the_word_files(db):
    definitions, corrections = word_file("definitions.json"), word_file("corrections.json")
    deck_names = {deck.id: deck.name for deck in db.scalars(select(Deck))}
    terms = {term.seed_key: term for term in db.scalars(select(Term))}
    for entry in word_file("terms.json"):
        key = entry["term"]
        term = terms.pop(key)
        assert term.word == corrections.get(key, {}).get("word", key)
        assert term.notes == "\n".join(entry["notes"])
        assert sorted((deck_names[d.deck_id], d.card_no) for d in term.decks) == sorted(
            (source["deck"], source["card_no"]) for source in entry["sources"]
        )
        assert [(s.pos, s.definition, s.synonyms) for s in term.senses] == [
            (new["pos"], new["definition"], new["synonyms"])
            for new in definitions[key]
            if "same_as" not in new
        ]
        # No original sentence is lost, whichever meaning it ended up with.
        texts = [example["text"] for sense in term.senses for example in sense.examples]
        fixes = {fix["from"]: fix["to"] for fix in corrections.get(key, {}).get("examples", [])}
        for sense in entry["senses"]:
            for sentence in sense["examples"]:
                assert set(fixes.get(sentence, [sentence])) <= set(texts), key
        assert len(texts) == len(set(texts)), key
    assert not terms


def test_definitions_follow_the_rules_for_added_words():
    """The same rules Claude gets for a word you add (app/claude.py)."""
    originals = {entry["term"]: entry["senses"] for entry in word_file("terms.json")}
    definitions = word_file("definitions.json")
    assert definitions.keys() == originals.keys()
    for word, meanings in definitions.items():
        numbers = [new["meaning"] for new in meanings if "meaning" in new]
        assert numbers == list(range(1, len(originals[word]) + 1)), word
        for new in meanings:
            if "same_as" in new:
                assert new["same_as"] < new["meaning"], word
                continue
            assert new["pos"] in get_args(PartOfSpeech), word
            definition = new["definition"]
            assert definition[0].islower() and not definition.endswith("."), word
            assert len(definition.split()) <= 20, word
            assert hide_word(definition, word) == definition, word
            synonyms = new["synonyms"]
            assert len(synonyms) == len(set(synonyms)) <= 5 and word not in synonyms, word
            if "meaning" not in new:
                assert new["example"], word


def test_every_deck_has_its_link(db):
    assert all(deck.source_url.startswith("https://") for deck in db.scalars(select(Deck)))


def test_every_meaning_has_a_sentence_that_uses_the_word(db):
    generated = 0
    for sense in db.scalars(select(Sense)):
        word = sense.term.word
        assert sense.examples, word
        for example in sense.examples:
            blanked = blank_sentence(example["text"], word)
            assert blanked, word
            if example["origin"] == "generated":
                generated += 1
                assert blanked.text.count(BLANK) == 1, word
                assert 12 <= len(example["text"].split()) <= 25, word
    # 7 of the added meanings took over a sentence from the cards.
    assert generated == 788 + 110 - 7


@pytest.fixture
def old_db(empty_db, tmp_path):
    """A database from before the sentences, typo fixes and standard definitions."""
    for path in get_settings().seed_dir.iterdir():
        if path.suffix in (".json", ".csv"):
            shutil.copy(path, tmp_path)
    for name in ("generated_examples.json", "corrections.json", "definitions.json"):
        (tmp_path / name).write_text("{}", encoding="utf-8")
    result = seed_database(empty_db, tmp_path)
    assert (result.senses, result.generated_sentences, result.standardized) == (1862, 0, 0)
    empty_db.execute(update(Sense).values(sentence_offered=False))
    empty_db.commit()
    return empty_db


@pytest.fixture
def old_client(old_db):
    return TestClient(app)


def find(client, word):
    return client.get("/api/terms/lookup", params={"word": word}).json()["term"]


def edit(client, old_word, **change):
    """Change the first meaning of a word, or the word itself."""
    term = find(client, old_word)
    sense = term["senses"][0]
    if "word" not in change:
        texts = [example["text"] for example in sense["examples"]]
        kept = {k: sense[k] for k in ("id", "pos", "definition", "synonyms")}
        change = {"senses": [{**kept, "examples": texts, **change}]}
    response = client.patch(f"/api/terms/{term['id']}", json=change)
    assert response.status_code == 200, response.text


def contents(db):
    """Every word with its meanings, leaving out ids and times."""
    db.expire_all()
    return {
        term.seed_key: (
            term.word,
            term.notes,
            [(s.pos, s.definition, s.synonyms, s.examples, s.origin) for s in term.senses],
        )
        for term in db.scalars(select(Term))
    }


def test_an_older_database_ends_up_the_same_as_a_new_one(old_db):
    result = seed_database(old_db)
    assert result == SeedResult(
        generated_sentences=788, corrected=30, standardized=1773, already_present=1773
    )
    upgraded = contents(old_db)
    before = snapshot(old_db)
    assert seed_database(old_db) == SeedResult(already_present=1773)
    assert snapshot(old_db) == before

    old_db.rollback()  # let go of the tables
    empty_database()
    seed_database(old_db)
    assert contents(old_db) == upgraded


def test_your_edits_are_left_alone(old_db, old_client):
    client = old_client
    edit(client, "libel", definition="my wording", examples=["Mine."])
    edit(client, "slander", examples=["Mine too."])
    edit(client, "snafu", word="SNAFU")
    edit(client, "boon", definition="my boon")
    edit(client, "whet", synonyms=["mine"])
    edit(client, "recluse", pos="noun")
    client.post(
        "/api/terms", json={"word": "forsake", "sense": {"pos": "verb", "definition": "mine"}}
    )
    old_db.expire_all()
    seed_database(old_db)

    libel = find(client, "libel")["senses"][0]
    assert (libel["definition"], libel["examples"][0]["text"]) == ("my wording", "Mine.")
    # Only the sentence was changed here, so the definition is still standardized.
    slander = find(client, "slander")["senses"][0]
    assert slander["definition"].startswith("a false spoken statement")
    assert [e["text"] for e in slander["examples"]] == ["Mine too."]
    assert find(client, "SNAFU")["senses"][0]["examples"] == []
    boon = find(client, "boon")["senses"]
    # The stray text at the end of the sentence goes, and no meaning is added.
    assert [s["definition"] for s in boon] == ["my boon"]
    assert boon[0]["examples"][0]["text"].endswith("the travel industry.")
    assert [s["synonyms"] for s in find(client, "whet")["senses"]] == [["mine"]]
    assert find(client, "recluse")["senses"][0]["definition"].startswith("shut off or apart")
    # Your own "forsake" keeps the spelling, so the misspelled one can't take it.
    assert find(client, "forsake")["senses"][0]["definition"] == "mine"
    assert find(client, "foresake") is not None


def test_answers_and_schedules_stay_with_their_words(old_db):
    """ "Modicum" had the same meaning twice, so one is removed unless it has answers."""
    modicum, abrogate = (
        old_db.scalar(select(Term).where(Term.word == word)) for word in ("modicum", "abrogate")
    )
    now = datetime.now(UTC)
    for term, sense in ((modicum, modicum.senses[0]), (abrogate, abrogate.senses[1])):
        old_db.add(Schedule(term_id=term.id, state=2, stability=9, difficulty=5, due=now))
        old_db.add(
            ReviewLog(
                term_id=term.id, sense_id=sense.id, mode="type_word", prompt="p", answer="a",
                correct=True, rating=3, changed_schedule=True,
            )
        )  # fmt: skip
    old_db.commit()
    before = snapshot(old_db)
    seed_database(old_db)
    after = snapshot(old_db)
    assert after["review_log"] == before["review_log"]
    assert after["schedule"] == before["schedule"]
    assert len(modicum.senses) == 1
    assert len(modicum.senses[0].examples) == 2
    assert len({s.definition for s in abrogate.senses}) == 1
    assert len(abrogate.senses) == 2


def test_a_change_you_take_back_stays(db, client):
    edit(client, "forsake", word="foresake")
    edit(client, "recluse", definition="shut off or apart from the world")
    db.expire_all()
    assert seed_database(db) == SeedResult(already_present=1773)
    assert find(client, "foresake") is not None
    assert find(client, "recluse")["senses"][0]["definition"] == "shut off or apart from the world"


def test_a_deleted_sentence_stays_deleted(db, client):
    libel = find(client, "libel")
    sense = libel["senses"][0]
    assert sense["examples"][0]["origin"] == "generated"
    bare = {"id": sense["id"], "pos": "noun", "definition": sense["definition"]}
    client.patch(f"/api/terms/{libel['id']}", json={"senses": [bare]})
    db.expire_all()
    seed_database(db)
    assert find(client, "libel")["senses"][0]["examples"] == []


def test_second_run_changes_nothing(db):
    before = snapshot(db)
    assert seed_database(db) == SeedResult(already_present=1773)
    assert snapshot(db) == before


def test_second_run_keeps_edits_schedules_and_answers(db, client):
    term = db.scalar(select(Term).where(Term.word == "libel"))
    sense = term.senses[0]
    edit = client.patch(
        f"/api/terms/{term.id}",
        json={
            "word": "libels",
            "notes": "mine",
            "suspended": True,
            "senses": [{"id": sense.id, "pos": "noun", "definition": "my wording"}],
        },
    )
    assert edit.status_code == 200
    client.post(
        "/api/terms", json={"word": "zarf", "sense": {"pos": "noun", "definition": "a cup holder"}}
    )
    now = datetime.now(UTC)
    db.add(Schedule(term_id=term.id, state=2, stability=12.5, difficulty=5.0, due=now))
    db.add(
        ReviewLog(
            term_id=term.id,
            sense_id=sense.id,
            mode="typed",
            prompt="p",
            answer="a",
            correct=True,
            rating=3,
            changed_schedule=True,
        )
    )
    db.get(StudySettings, 1).new_words_per_day = 25
    db.commit()

    before = snapshot(db)
    assert seed_database(db) == SeedResult(already_present=1773)
    assert snapshot(db) == before


def test_a_word_added_by_hand_is_not_overwritten(empty_db):
    empty_db.add(
        Term(
            word="Libel",
            word_key="libel",
            origin="added",
            senses=[Sense(position=1, pos="noun", definition="mine", origin="added")],
        )
    )
    empty_db.commit()
    result = seed_database(empty_db)
    assert (result.terms, result.skipped_added_by_hand) == (1772, 1)
    mine = empty_db.scalar(select(Term).where(Term.word_key == "libel"))
    assert [s.definition for s in mine.senses] == ["mine"]
