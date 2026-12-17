"""Whether the daily backups are being made. The backup container makes them."""

import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.engine import get_db
from app.db.models import ReviewLog
from app.study import clock

router = APIRouter(tags=["backups"])

_FILE_NAME = re.compile(r"stet-(\d{4}-\d{2}-\d{2})\.dump")


class BackupsOut(BaseModel):
    # The study day of the latest backup.
    last: date | None
    kept: int
    # Some answers have gone without a backup for more than a day.
    overdue: bool


@router.get("/backups")
def backups(db: Session = Depends(get_db)) -> BackupsOut:
    folder = get_settings().backup_dir
    names = [path.name for path in folder.iterdir()] if folder.is_dir() else []
    days = sorted(date.fromisoformat(m[1]) for name in names if (m := _FILE_NAME.fullmatch(name)))
    last = days[-1] if days else None

    # Each day's backup is made early on, so yesterday's answers are in today's.
    yesterday = clock.study_day(clock.now()) - timedelta(days=1)
    unsaved = select(func.count()).where(ReviewLog.answered_at < clock.day_start(yesterday))
    if last:
        unsaved = unsaved.where(ReviewLog.answered_at >= clock.day_start(last))
    return BackupsOut(last=last, kept=len(days), overdue=bool(db.scalar(unsaved)))
