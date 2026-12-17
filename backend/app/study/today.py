"""Decide what to study."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, joinedload

from app.db.models import ReviewLog, Schedule, StudySettings, Term, TermDeck
from app.study.clock import ZONE, day_start, study_day

FIRST_ANSWERS = (ReviewLog.changed_schedule, ReviewLog.overrides_id.is_(None))


def new_words_in_line() -> Select[tuple[Term]]:
    """Words you haven't started: the ones you added first, then deck order."""
    return (
        select(Term)
        .outerjoin(Term.schedule)
        .where(Schedule.term_id.is_(None), ~Term.suspended)
        .order_by(Term.queued_at.desc().nulls_last(), Term.seed_order, Term.id)
    )


@dataclass
class Plan:
    reviews: list[Term]
    new: list[Term]
    # Due words left for later days, because of the daily cap.
    postponed: int
    new_words_paused: bool


def plan_today(db: Session, moment: datetime) -> Plan:
    settings = db.get_one(StudySettings, 1)
    today = study_day(moment)
    start, end = day_start(today), day_start(today + timedelta(days=1))

    studied = (
        select(ReviewLog.term_id, func.min(ReviewLog.answered_at).label("first"))
        .where(*FIRST_ANSWERS)
        .group_by(ReviewLog.term_id)
        .subquery()
    )
    started_today = db.scalar(
        select(func.count())
        .select_from(studied)
        .join(Term, Term.id == studied.c.term_id)
        .where(studied.c.first >= start, Term.triage.is_distinct_from("known"))
    )
    # Extra words from the Study screen don't use up room for the day's reviews.
    reviewed = db.scalar(
        select(func.count()).where(
            *FIRST_ANSWERS, ReviewLog.source == "today", ReviewLog.answered_at >= start
        )
    )
    room = max(0, settings.session_cap - (reviewed or 0))

    due = db.scalars(
        select(Term)
        .join(Term.schedule)
        .options(joinedload(Term.schedule))
        .where(Schedule.due < end, ~Term.suspended)
        .order_by(Schedule.due, Term.id)
    ).all()
    reviews = list(due[:room])

    wanted = max(0, settings.new_words_per_day - (started_today or 0))
    n_new = min(wanted, room - len(reviews))
    new = db.scalars(new_words_in_line().options(joinedload(Term.schedule)).limit(n_new)).all()
    return Plan(
        reviews=reviews,
        new=list(new),
        postponed=len(due) - len(reviews),
        new_words_paused=len(due) > len(reviews) and wanted > 0,
    )


def words_to_study(
    db: Session,
    limit: int,
    deck_id: int | None = None,
    among: Collection[int] | None = None,
    matching: bool = False,
) -> list[Term]:
    """Words for the Study screen, from the whole list or one deck.

    Takes words that have never been answered first, at random, then the ones
    answered longest ago. Session by session that covers every word. Pairing a
    word in a matching game doesn't move it back in line for a real question.
    """
    last = select(ReviewLog.term_id, func.max(ReviewLog.answered_at).label("answered"))
    if not matching:
        last = last.where(ReviewLog.mode != "match")
    last = last.group_by(ReviewLog.term_id).subquery()
    query = (
        select(Term)
        .outerjoin(last, last.c.term_id == Term.id)
        .options(joinedload(Term.schedule))
        .where(~Term.suspended)
        .order_by(last.c.answered.asc().nulls_first(), func.random())
        .limit(limit)
    )
    if deck_id is not None:
        query = query.where(
            Term.id.in_(select(TermDeck.term_id).where(TermDeck.deck_id == deck_id))
        )
    if among is not None:
        query = query.where(Term.id.in_(among))
    return list(db.scalars(query))


def words_studied_since(db: Session, start: datetime) -> int:
    """Different words answered, on either screen."""
    query = select(func.count(ReviewLog.term_id.distinct())).where(ReviewLog.answered_at >= start)
    return db.scalar(query) or 0


def streak(db: Session, moment: datetime) -> int:
    """Days in a row with at least one answer. Today only counts once you've started."""
    local = func.timezone(ZONE.key, ReviewLog.answered_at)
    day = func.date(local - timedelta(hours=4))
    studied = set(db.scalars(select(day).where(ReviewLog.overrides_id.is_(None)).distinct()))
    current = study_day(moment)
    if current not in studied:
        current -= timedelta(days=1)
    length = 0
    while current in studied:
        length += 1
        current -= timedelta(days=1)
    return length
