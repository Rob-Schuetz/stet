"""Search, add and edit words."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import Select, case, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app import claude
from app.claude import PartOfSpeech
from app.config import MY_WORDS_DECK
from app.db.engine import get_db
from app.db.models import Deck, ReviewLog, Sense, Term, TermDeck
from app.strength import strength
from app.study.scheduling import clear_unchecked
from app.textnorm import clean, word_key

router = APIRouter(tags=["terms"])


def _required(text: str) -> str:
    text = clean(text)
    if not text:
        raise ValueError("can't be blank")
    return text


def _clean_list(items: list[str]) -> list[str]:
    """Drop blanks and repeats, keeping the order."""
    return list(dict.fromkeys(text for item in items if (text := clean(item))))


Word = Annotated[str, Field(max_length=80), AfterValidator(_required)]
Definition = Annotated[str, Field(max_length=1000), AfterValidator(_required)]
TextList = Annotated[
    list[Annotated[str, Field(max_length=1000)]],
    Field(max_length=50),
    AfterValidator(_clean_list),
]
Notes = Annotated[str, Field(max_length=5000), AfterValidator(str.strip)]


class StrictModel(BaseModel):
    """Reject unknown fields, so a misspelled one is not silently ignored."""

    model_config = ConfigDict(extra="forbid")


class SenseIn(StrictModel):
    pos: PartOfSpeech
    definition: Definition
    synonyms: TextList = []
    antonyms: TextList = []
    examples: TextList = []


class SenseEdit(SenseIn):
    # Leave the id out to add a new meaning.
    id: int | None = None


class TermCreate(StrictModel):
    word: Word
    notes: Notes = ""
    # Leave this out to have Claude fill in the entry.
    sense: SenseIn | None = None


class TermPatch(StrictModel):
    """Fields left out stay as they are. So do meanings left out of `senses`."""

    word: Word | None = None
    notes: Notes | None = None
    suspended: bool | None = None
    senses: list[SenseEdit] = Field(default=[], max_length=20)
    remove_sense_ids: list[int] = []


class ExampleOut(BaseModel):
    text: str
    origin: Literal["original", "generated", "added"]


class SenseOut(BaseModel):
    id: int
    pos: str
    definition: str
    synonyms: list[str]
    antonyms: list[str]
    examples: list[ExampleOut]
    origin: Literal["seed", "generated", "added"]


class TermDeckOut(BaseModel):
    id: int
    name: str
    card_no: int | None


class TermOut(BaseModel):
    id: int
    word: str
    notes: str
    origin: Literal["seed", "added"]
    suspended: bool
    strength: Literal["new", "unchecked", "weak", "medium", "strong"]
    # Start of the study day the word is due, in UTC.
    due: datetime | None
    created_at: datetime
    edited_at: datetime | None
    senses: list[SenseOut]
    decks: list[TermDeckOut]


class TermPage(BaseModel):
    total: int
    items: list[TermOut]


class LookupOut(BaseModel):
    term: TermOut | None


def term_out(term: Term) -> TermOut:
    links = sorted(term.decks, key=lambda link: link.deck.position)
    return TermOut(
        id=term.id,
        word=term.word,
        notes=term.notes,
        origin=term.origin,
        suspended=term.suspended,
        strength=strength(term.schedule),
        due=term.schedule.due if term.schedule else None,
        created_at=term.created_at,
        edited_at=term.edited_at,
        senses=[SenseOut.model_validate(s, from_attributes=True) for s in term.senses],
        decks=[
            TermDeckOut(id=link.deck_id, name=link.deck.name, card_no=link.card_no)
            for link in links
        ],
    )


def _with_details(query: Select[tuple[Term]]) -> Select[tuple[Term]]:
    return query.options(
        selectinload(Term.senses),
        selectinload(Term.decks).joinedload(TermDeck.deck),
        joinedload(Term.schedule),
    )


def load_term(db: Session, term_id: int) -> Term:
    term = db.scalar(_with_details(select(Term)).where(Term.id == term_id))
    if term is None:
        raise HTTPException(404, "That word doesn't exist")
    return term


def _find(db: Session, word: str) -> Term | None:
    return db.scalar(_with_details(select(Term)).where(Term.word_key == word_key(word)))


def _already_exists(term: Term) -> HTTPException:
    return HTTPException(
        409,
        {
            "message": f"“{term.word}” is already in your words",
            "term": term_out(term).model_dump(mode="json"),
        },
    )


def _my_words_deck(db: Session) -> Deck:
    """The deck for added words, created with the first one."""
    deck = db.scalar(select(Deck).where(Deck.name == MY_WORDS_DECK))
    if deck is None:
        last = db.scalar(select(func.max(Deck.position))) or 0
        deck = Deck(name=MY_WORDS_DECK, position=last + 1)
        db.add(deck)
        db.flush()
    return deck


def _new_sense(data: SenseIn, position: int) -> Sense:
    return Sense(
        position=position,
        pos=data.pos,
        definition=data.definition,
        synonyms=data.synonyms,
        antonyms=data.antonyms,
        examples=[{"text": text, "origin": "added"} for text in data.examples],
        origin="added",
    )


def _drafted_senses(draft: claude.Draft, first_position: int) -> list[Sense]:
    senses = []
    for position, data in enumerate(draft.senses, first_position):
        example = data.usable_example()
        senses.append(
            Sense(
                position=position,
                pos=data.pos,
                definition=clean(data.definition),
                synonyms=_clean_list(data.synonyms),
                antonyms=_clean_list(data.antonyms),
                examples=[{"text": clean(example), "origin": "generated"}] if example else [],
                origin="generated",
            )
        )
    return senses


def _ask_claude(word: str) -> claude.Draft:
    try:
        draft = claude.draft_entry(word)
    except claude.ClaudeUnavailable as exc:
        raise HTTPException(503, {"message": str(exc)}) from exc
    if not draft.recognized:
        raise HTTPException(
            422,
            {
                "message": f"Claude doesn’t recognize “{word}”",
                "did_you_mean": clean(draft.did_you_mean) or None,
            },
        )
    return draft


def _edit_sense(sense: Sense, data: SenseIn) -> None:
    # Text that is unchanged keeps its label. Anything you rewrite is yours.
    labels = {e["text"]: e["origin"] for e in sense.examples}
    if sense.origin == "generated" and data.definition != sense.definition:
        sense.origin = "added"
    sense.pos = data.pos
    sense.definition = data.definition
    sense.synonyms = data.synonyms
    sense.antonyms = data.antonyms
    sense.examples = [{"text": t, "origin": labels.get(t, "added")} for t in data.examples]


@router.get("/terms")
def search_terms(
    db: Session = Depends(get_db),
    q: Annotated[str, Query(max_length=200)] = "",
    deck: int | None = None,
    pos: str | None = None,
    show: Literal["all", "added", "no_example", "suspended"] = "all",
    sort: Literal["word", "newest"] = "word",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TermPage:
    def has_sense(*conditions):
        return exists().where(Sense.term_id == Term.id, *conditions)

    query = select(Term)
    order = [func.lower(Term.word), Term.id]
    if sort == "newest":
        order = [Term.created_at.desc(), *order]

    if q := clean(q):
        key = word_key(q)
        query = query.where(
            or_(
                Term.word_key.contains(key, autoescape=True),
                has_sense(Sense.definition.icontains(q, autoescape=True)),
                has_sense(func.array_to_string(Sense.synonyms, "\n").icontains(q, autoescape=True)),
            )
        )
        # Matches on the word itself come before matches on its meaning.
        closeness = case(
            (Term.word_key == key, 0),
            (Term.word_key.startswith(key, autoescape=True), 1),
            (Term.word_key.contains(key, autoescape=True), 2),
            else_=3,
        )
        order = [closeness, *order]
    if deck is not None:
        query = query.where(exists().where(TermDeck.term_id == Term.id, TermDeck.deck_id == deck))
    if pos:
        query = query.where(has_sense(Sense.pos == pos))
    if show == "added":
        query = query.where(
            or_(
                Term.origin == "added",
                Term.queued_at.is_not(None),
                has_sense(Sense.origin == "added"),
            )
        )
    elif show == "no_example":
        query = query.where(~has_sense(func.jsonb_array_length(Sense.examples) > 0))
    elif show == "suspended":
        query = query.where(Term.suspended)

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = _with_details(query).order_by(*order).limit(limit).offset(offset)
    return TermPage(total=total, items=[term_out(term) for term in db.scalars(page)])


# Declared before /terms/{term_id}, which would otherwise catch it.
@router.get("/terms/lookup")
def lookup_term(
    word: Annotated[str, Query(max_length=200)], db: Session = Depends(get_db)
) -> LookupOut:
    """The word if it is already here, ignoring case and accents."""
    term = _find(db, word)
    return LookupOut(term=term_out(term) if term else None)


@router.get("/terms/{term_id}")
def get_term(term_id: int, db: Session = Depends(get_db)) -> TermOut:
    return term_out(load_term(db, term_id))


def _refuse_if_taken(db: Session, word: str, term_id: int | None = None) -> None:
    existing = _find(db, word)
    if existing and existing.id != term_id:
        raise _already_exists(existing)


@router.post("/terms", status_code=201)
def add_term(data: TermCreate, db: Session = Depends(get_db)) -> TermOut:
    """Add a word. Without a `sense`, Claude writes the whole entry."""
    _refuse_if_taken(db, data.word)
    if data.sense:
        senses = [_new_sense(data.sense, 1)]
    else:
        db.rollback()  # don't hold a transaction open while Claude writes
        senses = _drafted_senses(_ask_claude(data.word), 1)
        if not senses:
            raise HTTPException(503, {"message": "Claude’s answer wasn’t usable. Try again."})
    term = Term(
        word=data.word,
        word_key=word_key(data.word),
        notes=data.notes,
        origin="added",
        queued_at=datetime.now(UTC),
        senses=senses,
    )
    try:
        term.decks.append(TermDeck(deck_id=_my_words_deck(db).id))
        db.add(term)
        db.commit()
    except IntegrityError:  # the same word was added a moment ago
        db.rollback()
        _refuse_if_taken(db, data.word)
        raise
    return term_out(load_term(db, term.id))


class AddAgainOut(BaseModel):
    term: TermOut
    # Nothing to move when you are already studying the word.
    moved_to_front: bool
    meanings_added: int
    problem: str | None


@router.post("/terms/{term_id}/add-again")
def add_again(term_id: int, db: Session = Depends(get_db)) -> AddAgainOut:
    """ "Add anyway", for a word that is already here.

    Moves it to the front of the new words, then has Claude add any common
    meaning it lacks. Moving still counts when Claude can't answer.
    """
    term = load_term(db, term_id)
    studying = term.schedule is not None and term.schedule.last_review is not None
    if not studying:
        clear_unchecked(db, term)  # adding it again means you don't know it
        term.queued_at = datetime.now(UTC)
    term.suspended = False
    my_words = _my_words_deck(db)
    if all(link.deck_id != my_words.id for link in term.decks):
        term.decks.append(TermDeck(deck_id=my_words.id))
    word, known = term.word, [f"{s.pos}: {s.definition}" for s in term.senses]
    db.commit()

    problem, added = None, 0
    try:
        draft = claude.draft_entry(word, known)
    except claude.ClaudeUnavailable as exc:
        problem = str(exc)
    else:
        db.expire_all()
        term = load_term(db, term_id)
        senses = _drafted_senses(draft, max(s.position for s in term.senses) + 1)
        if senses:
            added = len(senses)
            term.senses.extend(senses)
            term.edited_at = datetime.now(UTC)
            db.commit()
    db.expire_all()
    return AddAgainOut(
        term=term_out(load_term(db, term_id)),
        moved_to_front=not studying,
        meanings_added=added,
        problem=problem,
    )


def _content(term: Term) -> tuple:
    """Everything that counts as an edit. Suspending a word does not."""
    return (
        term.word,
        term.notes,
        [(s.pos, s.definition, s.synonyms, s.antonyms, s.examples) for s in term.senses],
    )


@router.patch("/terms/{term_id}")
def edit_term(term_id: int, data: TermPatch, db: Session = Depends(get_db)) -> TermOut:
    term = load_term(db, term_id)
    before = _content(term)
    senses = {sense.id: sense for sense in term.senses}

    # Check everything before changing anything.
    renamed = data.word is not None and data.word != term.word
    if renamed:
        _refuse_if_taken(db, data.word, term.id)
    removing = set(data.remove_sense_ids)
    if not senses.keys() >= {item.id for item in data.senses if item.id is not None} | removing:
        raise HTTPException(404, "That meaning no longer exists")
    if any(senses[sense_id].origin == "seed" for sense_id in removing):
        raise HTTPException(400, "Only meanings added in the app can be removed")
    if db.scalar(select(exists().where(ReviewLog.sense_id.in_(removing)))):
        raise HTTPException(400, "This meaning has answers recorded, so it can't be removed")
    if removing == senses.keys() and all(item.id is not None for item in data.senses):
        raise HTTPException(400, "A word needs at least one meaning")

    if renamed:
        term.word, term.word_key = data.word, word_key(data.word)
    if data.notes is not None:
        term.notes = data.notes
    if data.suspended is not None:
        term.suspended = data.suspended
    position = max(sense.position for sense in term.senses)
    for item in data.senses:
        if item.id is None:
            position += 1
            term.senses.append(_new_sense(item, position))
        else:
            _edit_sense(senses[item.id], item)
    for sense_id in removing:
        term.senses.remove(senses[sense_id])
    if _content(term) != before:
        term.edited_at = datetime.now(UTC)

    try:
        db.commit()
    except IntegrityError:  # another device took this word just now
        db.rollback()
        if data.word:
            _refuse_if_taken(db, data.word, term_id)
        raise
    db.expire_all()
    return term_out(load_term(db, term_id))
