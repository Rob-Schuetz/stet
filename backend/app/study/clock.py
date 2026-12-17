"""Study days. A day starts at 4 a.m. Pacific, so a late night counts as one day."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("America/Los_Angeles")
DAY_STARTS_AT = time(4)


def now() -> datetime:
    return datetime.now(UTC)


def study_day(moment: datetime) -> date:
    local = moment.astimezone(ZONE)
    return local.date() if local.time() >= DAY_STARTS_AT else local.date() - timedelta(days=1)


def day_start(day: date) -> datetime:
    """The moment a study day begins, in UTC."""
    return datetime.combine(day, DAY_STARTS_AT, tzinfo=ZONE).astimezone(UTC)
