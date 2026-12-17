"""SQLAlchemy engine and session management."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(
            get_settings().database_url,
            pool_pre_ping=True,
            connect_args={"options": "-c timezone=utc"},
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _session_factory


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a session."""
    with get_session_factory()() as session:
        yield session


# Changes to tables that earlier versions created. create_all() only adds whole
# tables. Each of these is safe to run again.
_UPGRADES = """
ALTER TABLE term ADD COLUMN IF NOT EXISTS queued_at TIMESTAMPTZ;
ALTER TABLE term ADD COLUMN IF NOT EXISTS triage VARCHAR;
ALTER TABLE term ADD COLUMN IF NOT EXISTS triaged_at TIMESTAMPTZ;
UPDATE term SET queued_at = created_at WHERE origin = 'added' AND queued_at IS NULL;

ALTER TABLE review_log ADD COLUMN IF NOT EXISTS hint_used BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE review_log ADD COLUMN IF NOT EXISTS confused_with_id INTEGER REFERENCES term (id);
ALTER TABLE review_log ADD COLUMN IF NOT EXISTS overrides_id BIGINT UNIQUE
    REFERENCES review_log (id);
ALTER TABLE review_log ADD COLUMN IF NOT EXISTS source VARCHAR NOT NULL DEFAULT 'today';
ALTER TABLE question ADD COLUMN IF NOT EXISTS source VARCHAR NOT NULL DEFAULT 'today';
ALTER TABLE question ADD COLUMN IF NOT EXISTS sentence TEXT;
ALTER TABLE question ADD COLUMN IF NOT EXISTS sentence_form VARCHAR;
ALTER TABLE sense ADD COLUMN IF NOT EXISTS sentence_offered BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE term ADD COLUMN IF NOT EXISTS corrected BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE term ADD COLUMN IF NOT EXISTS standardized BOOLEAN NOT NULL DEFAULT false;

CREATE OR REPLACE FUNCTION refuse_review_log_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'review_log is append-only';
END $$;
CREATE OR REPLACE TRIGGER review_log_append_only
    BEFORE UPDATE OR DELETE ON review_log
    FOR EACH ROW EXECUTE FUNCTION refuse_review_log_change();
"""


def create_all_tables() -> None:
    """Create missing tables and bring older ones up to date."""
    from app.db.models import Base

    engine = get_engine()
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql(_UPGRADES)


def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
