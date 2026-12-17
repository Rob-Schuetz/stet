"""The Progress screen: words by strength, recall, what's coming and what you miss."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.engine import get_db
from app.db.models import StudySettings
from app.study import clock
from app.study.forecast import forecast
from app.study.progress import most_missed, recall, words_by_strength

router = APIRouter(tags=["stats"])

RECALL_DAYS = 30


class Strengths(BaseModel):
    new: int
    unchecked: int
    weak: int
    medium: int
    strong: int
    suspended: int


class Recall(BaseModel):
    days: int
    remembered: int
    asked: int
    target: float


class ForecastDayOut(BaseModel):
    day: date
    reviews: int
    new: int


class MissedWordOut(BaseModel):
    term_id: int
    word: str
    definition: str
    days_missed: int
    days_studied: int


class StatsOut(BaseModel):
    words: Strengths
    recall: Recall
    forecast: list[ForecastDayOut]
    most_missed: list[MissedWordOut]


@router.get("/stats")
def stats(db: Session = Depends(get_db)) -> StatsOut:
    moment = clock.now()
    first_day = clock.study_day(moment) - timedelta(days=RECALL_DAYS - 1)
    remembered, asked = recall(db, since=clock.day_start(first_day))
    return StatsOut(
        words=Strengths(**words_by_strength(db)),
        recall=Recall(
            days=RECALL_DAYS,
            remembered=remembered,
            asked=asked,
            target=db.get_one(StudySettings, 1).recall_target,
        ),
        forecast=[
            ForecastDayOut(day=d.day, reviews=round(d.reviews), new=round(d.new))
            for d in forecast(db, moment)
        ],
        most_missed=[
            MissedWordOut(
                term_id=missed.term.id,
                word=missed.term.word,
                definition=missed.term.senses[0].definition,
                days_missed=missed.days_missed,
                days_studied=missed.days_studied,
            )
            for missed in most_missed(db)
        ],
    )
