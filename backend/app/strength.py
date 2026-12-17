"""Turn a schedule into a word's strength."""

from app.config import STRONG_ABOVE_DAYS, WEAK_BELOW_DAYS
from app.db.models import Schedule


def strength(schedule: Schedule | None) -> str:
    if schedule is None or schedule.stability is None:
        return "new"
    if schedule.last_review is None:
        return "unchecked"  # marked "know it", not checked yet
    if schedule.stability < WEAK_BELOW_DAYS:
        return "weak"
    if schedule.stability <= STRONG_ABOVE_DAYS:
        return "medium"
    return "strong"
