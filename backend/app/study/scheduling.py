"""Work out when each word is due, with FSRS.

A word's schedule is always rebuilt from its answers, which are never changed
or deleted. That makes correcting a grade safe: rebuild with the new grade.

FSRS works in whole study days here. An answer counts when the word is new or
due, and only once a day, so there are no "learning steps" of a few minutes.

Other answers are practice. Getting one right never moves the next review.
Getting one wrong brings the word back the next day.
"""

import random
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta

from fsrs import Card, Rating, Scheduler, State
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, aliased

from app.config import KNOWN_CHECK_DAYS, KNOWN_STABILITY_DAYS
from app.db.models import ReviewLog, Schedule, StudySettings, Term
from app.study.clock import day_start, study_day

# FSRS pauses to make up a unique number for each card that has none. Cards here
# are told apart by their word, so any number will do.
CARD_ID = 0


def at_midnight(day: date) -> datetime:
    """FSRS takes moments in UTC. One fixed time of day makes it count study days."""
    return datetime.combine(day, time(), tzinfo=UTC)


def fsrs_scheduler(recall_target: float) -> Scheduler:
    return Scheduler(desired_retention=recall_target, learning_steps=(), relearning_steps=())


@contextmanager
def _repeatable(term_id: int) -> Iterator[None]:
    """FSRS moves longer intervals by a few random days, so that words studied
    together drift apart. Use the same days each time a word is rebuilt."""
    state = random.getstate()
    random.seed(term_id)
    try:
        yield
    finally:
        random.setstate(state)


def new_card() -> Card:
    return Card(card_id=CARD_ID)


def known_card(day: date) -> Card:
    """A starting point for a word marked "know it", until its first check."""
    difficulty = (
        fsrs_scheduler(0.9).review_card(new_card(), Rating.Good, at_midnight(day))[0].difficulty
    )
    return Card(
        card_id=CARD_ID,
        state=State.Review,
        stability=KNOWN_STABILITY_DAYS,
        difficulty=difficulty,
        last_review=at_midnight(day),
    )


def counted_answers(db: Session, term_id: int) -> list[tuple[datetime, int]]:
    """(when, rating) for each answer that moved the schedule, with corrections."""
    rows = db.scalars(
        select(ReviewLog)
        .where(ReviewLog.term_id == term_id, ReviewLog.changed_schedule)
        .order_by(ReviewLog.answered_at, ReviewLog.id)
    ).all()
    corrected = {row.overrides_id: row.rating for row in rows if row.overrides_id}
    return [
        (row.answered_at, corrected.get(row.id, row.rating))
        for row in rows
        if row.overrides_id is None
    ]


def _missed_in_practice(db: Session, term_id: int, since: datetime) -> list[date]:
    """Days with a wrong practice answer that was not corrected."""
    correction = aliased(ReviewLog)
    moments = db.scalars(
        select(ReviewLog.answered_at)
        .outerjoin(correction, correction.overrides_id == ReviewLog.id)
        .where(
            ReviewLog.term_id == term_id,
            ~ReviewLog.changed_schedule,
            ~ReviewLog.correct,
            ReviewLog.answered_at >= since,
            correction.id.is_(None),
        )
    )
    return [study_day(moment) for moment in moments]


def rebuild_schedule(db: Session, term: Term) -> Schedule | None:
    """Replay a word's answers and save the schedule they lead to."""
    answers = counted_answers(db, term.id)
    if not answers:
        return term.schedule
    target = db.get_one(StudySettings, 1).recall_target
    scheduler = fsrs_scheduler(target)
    card = new_card()
    first_rating = answers[0][1]
    # A word that fails its first check wasn't known after all, so it starts as new.
    if term.triage == "known" and term.triaged_at and first_rating != Rating.Again:
        card = known_card(study_day(term.triaged_at))
    with _repeatable(term.id):
        for answered_at, rating in answers:
            card, _ = scheduler.review_card(
                card, Rating(rating), at_midnight(study_day(answered_at))
            )
    last_answer = answers[-1][0]
    misses = _missed_in_practice(db, term.id, since=last_answer)
    due = min([card.due.date(), *(day + timedelta(days=1) for day in misses)])

    schedule = term.schedule or Schedule(term_id=term.id)
    schedule.state = card.state.value
    schedule.step = card.step
    schedule.stability = card.stability
    schedule.difficulty = card.difficulty
    schedule.due = day_start(due)
    schedule.last_review = last_answer
    term.schedule = schedule
    return schedule


def schedule_known_checks(db: Session, terms: list[Term], moment: datetime) -> None:
    """Give words marked "know it" a first check, on the quietest days ahead."""
    today = study_day(moment)
    days = [today + timedelta(days=n) for n in range(1, KNOWN_CHECK_DAYS + 1)]
    load = dict.fromkeys(days, 0)
    counts = db.execute(
        select(Schedule.due, func.count())
        .where(
            Schedule.due >= day_start(days[0]), Schedule.due < day_start(days[-1]) + timedelta(1)
        )
        .group_by(Schedule.due)
    )
    for due, count in counts:
        if study_day(due) in load:
            load[study_day(due)] += count
    card = known_card(today)
    for term in terms:
        day = min(days, key=lambda d: (load[d], d))
        load[day] += 1
        term.schedule = Schedule(
            term_id=term.id,
            state=card.state.value,
            stability=card.stability,
            difficulty=card.difficulty,
            due=day_start(day),
        )


def clear_unchecked(db: Session, term: Term) -> None:
    """Undo a "know it" that has not been checked yet."""
    if term.schedule and term.schedule.last_review is None:
        db.execute(delete(Schedule).where(Schedule.term_id == term.id))
        db.expire(term, ["schedule"])
    term.triage = None
    term.triaged_at = None
