"""Estimate how many words the daily review will bring in the weeks ahead.

Plays out each day with the same rules as the daily review: due words first,
oldest first, then new ones, up to the daily limit. Each answer comes out right
as often as FSRS expects. It assumes you study every day, starting today.
"""

import random
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import NamedTuple

from fsrs import Card, Rating, Scheduler, State
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Schedule, StudySettings, Term
from app.study.clock import study_day
from app.study.progress import answers_that_counted
from app.study.scheduling import CARD_ID, at_midnight, fsrs_scheduler, known_card, new_card
from app.study.today import new_words_in_line, plan_today

# The average of a few tries, so that luck doesn't show up as a busy day.
TRIES = 5


@dataclass
class ForecastDay:
    day: date
    reviews: float = 0
    new: float = 0


class _Word(NamedTuple):
    due: date
    card: Card
    # Marked "know it" and not checked yet. A miss starts it over as a new word.
    unchecked: bool = False


@contextmanager
def _same_luck(seed: int) -> Iterator[None]:
    """Give the same forecast each time it is opened on the same day."""
    state = random.getstate()
    random.seed(seed)
    try:
        yield
    finally:
        random.setstate(state)


def _chance_new_word_is_known(db: Session) -> float:
    """From your own first answers. Until there are enough of them, about half."""
    answers = answers_that_counted().subquery()
    right, total = db.execute(
        select(func.count().filter(answers.c.right), func.count()).where(answers.c.nth == 1)
    ).one()
    return (right + 10) / (total + 20)


def _started_words(db: Session, today: date) -> dict[int, _Word]:
    words = {}
    for schedule, triaged_at in db.execute(
        select(Schedule, Term.triaged_at).join(Schedule.term).where(~Term.suspended)
    ):
        if schedule.last_review:
            card = Card(
                card_id=CARD_ID,
                state=State(schedule.state),
                step=schedule.step,
                stability=schedule.stability,
                difficulty=schedule.difficulty,
                last_review=at_midnight(study_day(schedule.last_review)),
            )
        else:
            card = known_card(study_day(triaged_at) if triaged_at else today)
        words[schedule.term_id] = _Word(
            study_day(schedule.due), card, unchecked=schedule.last_review is None
        )
    return words


def _study(scheduler: Scheduler, word: _Word | None, day: date, knows_new_word: float) -> _Word:
    """Answer a word, right or wrong by chance."""
    moment = at_midnight(day)
    chance = scheduler.get_card_retrievability(word.card, moment) if word else knows_new_word
    right = random.random() < chance
    starts_over = word is None or (word.unchecked and not right)
    card, _ = scheduler.review_card(
        new_card() if starts_over else word.card, Rating.Good if right else Rating.Again, moment
    )
    return _Word(card.due.date(), card)


def forecast(db: Session, moment: datetime, days: int = 30) -> list[ForecastDay]:
    """Words to study on each of the next days, starting tomorrow."""
    settings = db.get_one(StudySettings, 1)
    scheduler = fsrs_scheduler(settings.recall_target)
    today = study_day(moment)
    plan = plan_today(db, moment)
    started = _started_words(db, today)
    in_line = db.scalar(select(func.count()).select_from(new_words_in_line().subquery())) or 0
    knows_new_word = _chance_new_word_is_known(db)

    result = [ForecastDay(today + timedelta(days=n)) for n in range(1, days + 1)]
    with _same_luck(today.toordinal()):
        for _ in range(TRIES):
            words = dict(started)
            for term in plan.reviews + plan.new:
                words[term.id] = _study(scheduler, words.get(term.id), today, knows_new_word)
            new_left = in_line - len(plan.new)
            for entry in result:
                due = sorted(
                    (word.due, id_) for id_, word in words.items() if word.due <= entry.day
                )
                reviews = [id_ for _, id_ in due[: settings.session_cap]]
                room = settings.session_cap - len(reviews)
                new = min(settings.new_words_per_day, room, new_left)
                # New words get made-up ids, below those of real words.
                for id_ in [*reviews, *range(-new_left, new - new_left)]:
                    words[id_] = _study(scheduler, words.get(id_), entry.day, knows_new_word)
                new_left -= new
                entry.reviews += len(reviews) / TRIES
                entry.new += new / TRIES
    return result
