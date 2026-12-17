"""Study days. A day starts at 4 a.m. Pacific, so a late night counts as one day."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, func

ZONE = ZoneInfo("America/Los_Angeles")
DAY_STARTS_AT = time(4)


def now() -> datetime:
    return datetime.now(UTC)


def study_day(moment: datetime) -> date:
    local = moment.astimezone(ZONE)
    return local.date() if local.time() >= DAY_STARTS_AT else local.date() - timedelta(days=1)


def study_day_of(moment: ColumnElement[datetime]) -> ColumnElement[date]:
    """study_day() for a database column."""
    return func.date(func.timezone(ZONE.key, moment) - timedelta(hours=DAY_STARTS_AT.hour))


def day_start(day: date) -> datetime:
    """The moment a study day begins, in UTC."""
    return datetime.combine(day, DAY_STARTS_AT, tzinfo=ZONE).astimezone(UTC)
