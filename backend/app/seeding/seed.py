"""Load the word files into the database.

Runs at every start and only adds what is missing. A word that is already in
the database is skipped whole, so edits, schedules and answers are never
touched, even when the word files change.

    python -m app.seeding.seed
"""

import csv
import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Deck, Sense, StudySettings, Term, TermDeck
from app.textnorm import word_key

logger = logging.getLogger(__name__)

# Held while seeding, so two starts at once cannot both insert the words.
_ADVISORY_LOCK = 7838


@dataclass
class SeedResult:
    decks: int = 0
    terms: int = 0
    senses: int = 0
    cards: int = 0
    already_present: int = 0
    # Words in the file that were already added by hand. The hand-added one wins.
    skipped_added_by_hand: int = 0


def read_decks(seed_dir: Path) -> dict[str, str]:
    """Deck name -> source link, in the original deck order."""
    decks: dict[str, str] = {}
    with open(seed_dir / "vocabulary_terms.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            decks.setdefault(row["deck"], row["deck_url"])
    return decks


def seed_database(session: Session, seed_dir: Path | None = None) -> SeedResult:
    seed_dir = seed_dir or get_settings().seed_dir
    result = SeedResult()
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _ADVISORY_LOCK})

    if session.get(StudySettings, 1) is None:
        session.add(StudySettings(id=1))

    decks = {deck.name: deck for deck in session.scalars(select(Deck))}
    for position, (name, url) in enumerate(read_decks(seed_dir).items(), 1):
        if name not in decks:
            decks[name] = Deck(name=name, source_url=url or None, position=position)
            session.add(decks[name])
            result.decks += 1
    session.flush()

    seeded = set(session.scalars(select(Term.seed_key).where(Term.seed_key.is_not(None))))
    taken = set(session.scalars(select(Term.word_key)))
    entries = json.loads((seed_dir / "terms.json").read_text(encoding="utf-8"))
    for order, entry in enumerate(entries, 1):
        seed_key = entry["term"]
        key = word_key(seed_key)
        if seed_key in seeded:
            result.already_present += 1
            continue
        if key in taken:
            result.skipped_added_by_hand += 1
            continue
        term = Term(
            word=entry["term"],
            word_key=key,
            notes="\n".join(entry["notes"]),
            origin="seed",
            seed_key=seed_key,
            seed_order=order,
        )
        for position, sense in enumerate(entry["senses"], 1):
            term.senses.append(
                Sense(
                    position=position,
                    pos=sense["pos"],
                    definition=sense["definition"],
                    synonyms=sense["synonyms"],
                    antonyms=sense["antonyms"],
                    examples=[{"text": t, "origin": "original"} for t in sense["examples"]],
                    origin="seed",
                    deck_id=decks[sense["deck"]].id,
                )
            )
        for source in entry["sources"]:
            term.decks.append(TermDeck(deck_id=decks[source["deck"]].id, card_no=source["card_no"]))
        session.add(term)
        taken.add(key)
        result.terms += 1
        result.senses += len(entry["senses"])
        result.cards += len(entry["sources"])

    session.commit()
    return result


def main() -> None:
    from app.db.engine import create_all_tables, get_session_factory

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    create_all_tables()
    with get_session_factory()() as session:
        logger.info("Seed finished: %s", asdict(seed_database(session)))


if __name__ == "__main__":
    main()
