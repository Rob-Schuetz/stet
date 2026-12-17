"""Look back over your answers: how much you remember, and what you miss."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.db.models import ReviewLog, Schedule, Term
from app.strength import strength
from app.study.clock import study_day_of

# A word shows up as missed often from this many days with a miss.
MISSED_OFTEN_DAYS = 2

_Correction = aliased(ReviewLog)
_CORRECTED = _Correction.id.is_not(None)


def _answers(*columns) -> Select:
    """Every answer, joined to its "I was right" correction if it has one."""
    return (
        select(*columns)
        .select_from(ReviewLog)
        .outerjoin(_Correction, _Correction.overrides_id == ReviewLog.id)
        .where(ReviewLog.overrides_id.is_(None))
    )


def answers_that_counted() -> Select:
    """The answers that set a schedule, at most one a day for each word.

    `nth` counts them for each word. The first shows what you knew beforehand,
    and the rest show what you remembered.
    """
    nth = func.row_number().over(
        partition_by=ReviewLog.term_id, order_by=(ReviewLog.answered_at, ReviewLog.id)
    )
    return _answers(
        ReviewLog.answered_at,
        or_(ReviewLog.correct, _CORRECTED).label("right"),
        nth.label("nth"),
    ).where(ReviewLog.changed_schedule)


def recall(db: Session, since: datetime) -> tuple[int, int]:
    """(remembered, asked) for words that came back for review."""
    answers = answers_that_counted().subquery()
    remembered, asked = db.execute(
        select(func.count().filter(answers.c.right), func.count()).where(
            answers.c.nth > 1, answers.c.answered_at >= since
        )
    ).one()
    return remembered, asked


def words_by_strength(db: Session) -> dict[str, int]:
    """How many words are at each strength. Suspended words are counted apart."""
    counts = dict.fromkeys(("new", "unchecked", "weak", "medium", "strong", "suspended"), 0)
    for schedule, suspended in db.execute(
        select(Schedule, Term.suspended).select_from(Term).outerjoin(Term.schedule)
    ):
        counts["suspended" if suspended else strength(schedule)] += 1
    return counts


@dataclass
class MissedWord:
    term: Term
    days_missed: int
    days_studied: int


def most_missed(db: Session, limit: int = 10) -> list[MissedWord]:
    """Words you got wrong on the most days. Several misses in a day count once."""
    day = study_day_of(ReviewLog.answered_at)
    missed_day = case((~ReviewLog.correct & ~_CORRECTED, day))
    days_missed = func.count(missed_day.distinct())
    rows = db.execute(
        _answers(Term, days_missed, func.count(day.distinct()))
        .join(Term, Term.id == ReviewLog.term_id)
        .where(~Term.suspended)
        .group_by(Term.id)
        .having(days_missed >= MISSED_OFTEN_DAYS)
        .order_by(days_missed.desc(), func.max(missed_day).desc(), Term.word)
        .limit(limit)
    )
    return [MissedWord(term, missed, studied) for term, missed, studied in rows]
