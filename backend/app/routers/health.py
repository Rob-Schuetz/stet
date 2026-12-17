from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import claude
from app.db.engine import get_db
from app.db.models import Term

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    """Container health check. Fails when the database can't be reached."""
    try:
        words = db.scalar(select(func.count()).select_from(Term))
    except SQLAlchemyError as exc:
        raise HTTPException(503, "The database is not reachable") from exc
    return {"status": "ok", "words": words, "claude": claude.is_set_up()}
