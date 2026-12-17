"""Database tables.

Every time is stored in UTC. `origin` records who wrote something: "seed" for
the word files, "generated" for Claude, "added" for anything typed in the app.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class Deck(Base):
    __tablename__ = "deck"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, unique=True)
    source_url: Mapped[str | None] = mapped_column(String)
    position: Mapped[int] = mapped_column(Integer)


class Term(Base):
    __tablename__ = "term"
    __table_args__ = (CheckConstraint("origin IN ('seed', 'added')", name="term_origin"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    word: Mapped[str] = mapped_column(String)
    # Normalized word (app/textnorm.py). Stops the same word being added twice.
    word_key: Mapped[str] = mapped_column(String, unique=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[str] = mapped_column(String)
    # The word as it stands in terms.json. Never changes, so the seed loader
    # still recognizes a word after it has been renamed in the app.
    seed_key: Mapped[str | None] = mapped_column(String, unique=True)
    seed_order: Mapped[int | None] = mapped_column(Integer)
    suspended: Mapped[bool] = mapped_column(Boolean, default=False)
    # Set when you add a word, which puts it ahead of the original decks in the
    # line of new words. The latest goes first.
    queued_at: Mapped[datetime | None]
    # Your choice in the quick sort: "known", "learn" or not sorted yet.
    triage: Mapped[str | None] = mapped_column(String)
    triaged_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    edited_at: Mapped[datetime | None]
    # Set once the seed loader has corrected this word's typos, so that a change
    # you make afterwards stands.
    corrected: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # The same, for the standardized definitions.
    standardized: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    senses: Mapped[list["Sense"]] = relationship(
        back_populates="term", order_by="Sense.position", cascade="all, delete-orphan"
    )
    decks: Mapped[list["TermDeck"]] = relationship(
        back_populates="term", cascade="all, delete-orphan"
    )
    schedule: Mapped["Schedule | None"] = relationship(back_populates="term")


class Sense(Base):
    __tablename__ = "sense"
    __table_args__ = (
        UniqueConstraint("term_id", "position", name="sense_term_position"),
        CheckConstraint("origin IN ('seed', 'generated', 'added')", name="sense_origin"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    term_id: Mapped[int] = mapped_column(ForeignKey("term.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    pos: Mapped[str] = mapped_column(String)
    definition: Mapped[str] = mapped_column(Text)
    synonyms: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    antonyms: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    # [{"text": "...", "origin": "original" | "generated" | "added"}]
    examples: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)
    origin: Mapped[str] = mapped_column(String)
    deck_id: Mapped[int | None] = mapped_column(ForeignKey("deck.id"))
    # Set once the seed loader has offered its generated sentence, so that a
    # sentence you delete doesn't come back.
    sentence_offered: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    term: Mapped[Term] = relationship(back_populates="senses")


class TermDeck(Base):
    __tablename__ = "term_deck"

    term_id: Mapped[int] = mapped_column(ForeignKey("term.id"), primary_key=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("deck.id"), primary_key=True, index=True)
    # Number of the original card. Empty for words added in the app.
    card_no: Mapped[int | None] = mapped_column(Integer)

    term: Mapped[Term] = relationship(back_populates="decks")
    deck: Mapped[Deck] = relationship()


class Schedule(Base):
    """One FSRS schedule per word. No row means the word is still new.

    Rebuilt from the review log after each answer (app/study/scheduling.py).
    A word marked "know it" has a row with no last_review until it is checked.
    """

    __tablename__ = "schedule"

    term_id: Mapped[int] = mapped_column(ForeignKey("term.id"), primary_key=True)
    state: Mapped[int] = mapped_column(SmallInteger)
    step: Mapped[int | None] = mapped_column(SmallInteger)
    stability: Mapped[float | None] = mapped_column(Float)
    difficulty: Mapped[float | None] = mapped_column(Float)
    due: Mapped[datetime] = mapped_column(index=True)
    last_review: Mapped[datetime | None]

    term: Mapped[Term] = relationship(back_populates="schedule")


class ReviewLog(Base):
    """Every answer ever given. Append-only: a trigger refuses changes and deletes.

    Correcting a grade adds a row that points at the answer it corrects.
    """

    __tablename__ = "review_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    term_id: Mapped[int] = mapped_column(ForeignKey("term.id"), index=True)
    sense_id: Mapped[int | None] = mapped_column(ForeignKey("sense.id"))
    mode: Mapped[str] = mapped_column(String)
    prompt: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    correct: Mapped[bool] = mapped_column(Boolean)
    # FSRS ratings: 1 Again, 2 Hard, 3 Good
    rating: Mapped[int | None] = mapped_column(SmallInteger)
    response_ms: Mapped[int | None] = mapped_column(Integer)
    changed_schedule: Mapped[bool] = mapped_column(Boolean)
    # Where it was asked: "today" for the daily review, "study" for the Study screen.
    source: Mapped[str] = mapped_column(String, default="today", server_default="today")
    answered_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    hint_used: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # The other word that was picked or typed by mistake, if any.
    confused_with_id: Mapped[int | None] = mapped_column(ForeignKey("term.id"))
    overrides_id: Mapped[int | None] = mapped_column(ForeignKey("review_log.id"), unique=True)


class Question(Base):
    """A question that was asked, kept on the server so the browser never holds
    the answer. Deleted after a few days; the answers stay in the review log."""

    __tablename__ = "question"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    term_id: Mapped[int] = mapped_column(ForeignKey("term.id"))
    sense_id: Mapped[int] = mapped_column(ForeignKey("sense.id", ondelete="CASCADE"))
    mode: Mapped[str] = mapped_column(String)
    prompt: Mapped[str] = mapped_column(Text)
    # Multiple choice: [{"text": "...", "term_id": 1}]. The right one has this
    # question's term_id.
    options: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    # Typed questions: the example sentence with the word blanked out, and the
    # form of the word that fills the blank.
    sentence: Mapped[str | None] = mapped_column(Text)
    sentence_form: Mapped[str | None] = mapped_column(String)
    hint_used: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String, default="today", server_default="today")
    log_id: Mapped[int | None] = mapped_column(ForeignKey("review_log.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)


class StudySettings(Base):
    """Study settings, held in a single row."""

    __tablename__ = "settings"
    __table_args__ = (CheckConstraint("id = 1", name="settings_single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False, default=1)
    new_words_per_day: Mapped[int] = mapped_column(Integer, default=10)
    recall_target: Mapped[float] = mapped_column(Float, default=0.9)
    session_cap: Mapped[int] = mapped_column(Integer, default=100)
    pairs_per_match: Mapped[int] = mapped_column(Integer, default=6)
