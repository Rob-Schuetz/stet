from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.engine import get_db
from app.db.models import Deck, TermDeck

router = APIRouter(tags=["decks"])


class DeckOut(BaseModel):
    id: int
    name: str
    source_url: str | None
    words: int


@router.get("/decks")
def list_decks(db: Session = Depends(get_db)) -> list[DeckOut]:
    rows = db.execute(
        select(Deck, func.count(TermDeck.term_id))
        .outerjoin(TermDeck)
        .group_by(Deck.id)
        .order_by(Deck.position)
    )
    return [
        DeckOut(id=deck.id, name=deck.name, source_url=deck.source_url, words=words)
        for deck, words in rows
    ]
