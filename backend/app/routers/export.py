"""CSV export: one row per word, with every meaning."""

import csv
import io
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.db.engine import get_db
from app.db.models import Sense, Term, TermDeck
from app.strength import strength

router = APIRouter(tags=["export"])

COLUMNS = [
    "term",
    "part_of_speech",
    "definition",
    "synonyms",
    "antonyms",
    "example",
    "example_source",
    "note",
    "decks",
    "origin",
    "suspended",
    "strength",
    "stability_days",
    "due_utc",
]


def _per_sense(senses: list[Sense], value: Callable[[Sense], str]) -> str:
    """Join one value per meaning, numbered when the word has more than one."""
    if len(senses) == 1:
        return value(senses[0])
    return "\n".join(f"{i}. {v}" for i, s in enumerate(senses, 1) if (v := value(s)))


def _row(term: Term) -> list[str | int | float]:
    senses, schedule = term.senses, term.schedule
    decks = sorted(term.decks, key=lambda link: link.deck.position)
    stability = schedule.stability if schedule else None
    return [
        term.word,
        _per_sense(senses, lambda s: s.pos),
        _per_sense(senses, lambda s: s.definition),
        _per_sense(senses, lambda s: ", ".join(s.synonyms)),
        _per_sense(senses, lambda s: ", ".join(s.antonyms)),
        _per_sense(senses, lambda s: " | ".join(e["text"] for e in s.examples)),
        _per_sense(senses, lambda s: ", ".join(dict.fromkeys(e["origin"] for e in s.examples))),
        term.notes,
        "; ".join(link.deck.name for link in decks),
        term.origin,
        "yes" if term.suspended else "no",
        strength(schedule),
        round(stability, 1) if stability is not None else "",
        schedule.due.isoformat(timespec="seconds") if schedule else "",
    ]


@router.get("/export.csv")
def export_csv(db: Session = Depends(get_db)) -> Response:
    terms = db.scalars(
        select(Term)
        .options(
            selectinload(Term.senses),
            selectinload(Term.decks).joinedload(TermDeck.deck),
            joinedload(Term.schedule),
        )
        .order_by(func.lower(Term.word))
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(COLUMNS)
    writer.writerows(_row(term) for term in terms)
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
    return Response(
        # The byte-order mark makes Excel read accented letters correctly.
        content=buffer.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="stet-words-{today}.csv"'},
    )
