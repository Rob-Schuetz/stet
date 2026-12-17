"""Load the word files into the database.

Runs at every start and only adds what is missing. A word that is already in
the database is skipped whole, so edits, schedules and answers are never
touched, even when the word files change. There are three exceptions, each
applied once and never to text you have changed:

- a generated example sentence for each meaning that has none
- the typos listed in corrections.json
- the standardized meanings in definitions.json

    python -m app.seeding.seed
"""

import csv
import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.db.models import Deck, ReviewLog, Sense, StudySettings, Term, TermDeck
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
    generated_sentences: int = 0
    corrected: int = 0
    standardized: int = 0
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


def read_generated_examples(seed_dir: Path) -> dict[str, dict[str, str]]:
    """Word -> number of the meaning, counted from 1 -> sentence."""
    return json.loads((seed_dir / "generated_examples.json").read_text(encoding="utf-8"))


def _offer_sentences(session: Session, entries: list[dict], generated: dict) -> int:
    """Add a generated sentence to each original meaning without one, once.

    A meaning you reworded, or a word you renamed, is left as it is, because the
    sentence may no longer fit.
    """
    originals = {
        (entry["term"], position): sense["definition"]
        for entry in entries
        for position, sense in enumerate(entry["senses"], 1)
    }
    added = 0
    senses = session.execute(
        select(Sense, Term.seed_key, Term.word)
        .join(Term)
        .where(Sense.origin == "seed", ~Sense.sentence_offered)
    )
    for sense, seed_key, word in senses.all():
        sentence = generated.get(seed_key, {}).get(str(sense.position))
        unchanged = word == seed_key and sense.definition == originals.get(
            (seed_key, sense.position)
        )
        if sentence and unchanged and not sense.examples:
            sense.examples = [{"text": sentence, "origin": "generated"}]
            added += 1
        sense.sentence_offered = True
    return added


def read_corrections(seed_dir: Path) -> dict[str, dict]:
    """Typos in terms.json, by word. Each lists the exact text and its replacement."""
    return json.loads((seed_dir / "corrections.json").read_text(encoding="utf-8"))


def _correct(session: Session, corrections: dict[str, dict]) -> int:
    """Fix known typos, once for each word, where the text is still as it was loaded."""
    corrected = 0
    terms = session.scalars(select(Term).where(Term.seed_key.in_(corrections), ~Term.corrected))
    for term in terms.all():
        fixes = corrections[term.seed_key]
        definitions = {fix["from"]: fix["to"] for fix in fixes.get("definitions", [])}
        sentences = {fix["from"]: fix["to"] for fix in fixes.get("examples", [])}
        changed = False
        for sense in term.senses:
            if sense.definition in definitions:
                sense.definition = definitions[sense.definition]
                changed = True
            if any(example["text"] in sentences for example in sense.examples):
                sense.examples = [
                    {**example, "text": text}
                    for example in sense.examples
                    for text in sentences.get(example["text"], [example["text"]])
                ]
                changed = True
        if "word" in fixes and term.word == term.seed_key:
            key = word_key(fixes["word"])
            if not session.scalar(select(Term.id).where(Term.word_key == key)):
                term.word, term.word_key = fixes["word"], key
                changed = True
        term.corrected = True
        corrected += changed
    return corrected


def read_definitions(seed_dir: Path) -> dict[str, list[dict]]:
    """Standardized meanings, by word. `meaning` is the number of the original
    meaning it replaces. One with `same_as` repeats another, and one without a
    number is new."""
    return json.loads((seed_dir / "definitions.json").read_text(encoding="utf-8"))


def _standardize(
    session: Session, entries: list[dict], corrections: dict, generated: dict, definitions: dict
) -> int:
    """Replace the original meanings, once for each word, where they are unchanged."""
    originals = {entry["term"]: entry["senses"] for entry in entries}
    has_answers = set(session.scalars(select(ReviewLog.sense_id).distinct()))
    standardized = 0
    terms = session.scalars(
        select(Term)
        .options(selectinload(Term.senses))
        .where(Term.seed_key.in_(definitions), ~Term.standardized)
    )
    for term in terms.all():
        key = term.seed_key
        term.standardized = True
        typos = {fix["from"]: fix["to"] for fix in corrections.get(key, {}).get("definitions", [])}
        before = {
            number: (sense["pos"], typos.get(sense["definition"], sense["definition"]))
            + (sense["synonyms"],)
            for number, sense in enumerate(originals[key], 1)
        }
        unchanged = {
            sense.position: sense
            for sense in term.senses
            if (sense.pos, sense.definition, sense.synonyms) == before.get(sense.position)
        }
        edited = unchanged.keys() != before.keys() or len(term.senses) != len(before)
        next_position = max((sense.position for sense in term.senses), default=0) + 1
        for new in definitions[key]:
            sense = unchanged.get(new.get("meaning"))
            if "same_as" in new:
                first = unchanged.get(new["same_as"])
                if sense is None or first is None:
                    continue
                if sense.id in has_answers:
                    # It can't be removed, so make it match.
                    sense.pos, sense.definition = first.pos, first.definition
                    sense.synonyms = first.synonyms
                else:
                    shown = [example["text"] for example in first.examples]
                    more = [e for e in sense.examples if e["text"] not in shown]
                    first.examples = first.examples + more
                    term.senses.remove(sense)
            elif "meaning" in new:
                if sense is None:
                    continue
                sense.pos, sense.definition = new["pos"], new["definition"]
                sense.synonyms = new["synonyms"]
                old = generated.get(key, {}).get(str(sense.position))
                if "example" in new and sense.examples == [{"text": old, "origin": "generated"}]:
                    sense.examples = [{"text": new["example"], "origin": "generated"}]
            elif not edited:
                # Some original sentences were about this meaning all along.
                moved = [e for s in term.senses for e in s.examples if e["text"] == new["example"]]
                for other in term.senses:
                    other.examples = [e for e in other.examples if e not in moved]
                term.senses.append(
                    Sense(
                        position=next_position,
                        pos=new["pos"],
                        definition=new["definition"],
                        synonyms=new["synonyms"],
                        examples=moved or [{"text": new["example"], "origin": "generated"}],
                        origin="generated",
                    )
                )
                next_position += 1
        standardized += bool(unchanged)
    return standardized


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

    session.flush()
    generated = read_generated_examples(seed_dir)
    result.generated_sentences = _offer_sentences(session, entries, generated)
    corrections = read_corrections(seed_dir)
    result.corrected = _correct(session, corrections)
    result.standardized = _standardize(
        session, entries, corrections, generated, read_definitions(seed_dir)
    )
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
