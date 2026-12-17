import json
from datetime import UTC, datetime

from sqlalchemy import func, select, text

from app.config import get_settings
from app.db.models import Base, Deck, ReviewLog, Schedule, Sense, StudySettings, Term, TermDeck
from app.seeding.seed import SeedResult, seed_database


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
    assert seed_database(empty_db) == SeedResult(decks=36, terms=1773, senses=1862, cards=1793)
    assert count(empty_db, Term) == 1773
    assert count(empty_db, Sense) == 1862
    assert count(empty_db, TermDeck) == 1793
    assert count(empty_db, Deck) == 36


def test_database_matches_the_word_file(db):
    entries = json.loads((get_settings().seed_dir / "terms.json").read_text(encoding="utf-8"))
    deck_names = {deck.id: deck.name for deck in db.scalars(select(Deck))}
    stored = [
        {
            "term": term.word,
            "senses": [
                {
                    "pos": s.pos,
                    "definition": s.definition,
                    "synonyms": s.synonyms,
                    "antonyms": s.antonyms,
                    "examples": [e["text"] for e in s.examples],
                    "deck": deck_names[s.deck_id],
                }
                for s in term.senses
            ],
            "notes": term.notes.split("\n") if term.notes else [],
            "sources": sorted((deck_names[d.deck_id], d.card_no) for d in term.decks),
        }
        for term in db.scalars(select(Term).order_by(Term.seed_order))
    ]
    for entry in entries:
        entry["sources"] = sorted((s["deck"], s["card_no"]) for s in entry["sources"])
    assert stored == entries


def test_every_deck_has_its_link_and_every_sentence_is_original(db):
    assert all(deck.source_url.startswith("https://") for deck in db.scalars(select(Deck)))
    origins = {e["origin"] for s in db.scalars(select(Sense)) for e in s.examples}
    assert origins == {"original"}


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
