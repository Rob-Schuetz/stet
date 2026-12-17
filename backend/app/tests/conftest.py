"""Shared test setup.

Tests run against their own database, created next to the real one and emptied
on every run. They never connect to the database that holds your words.
"""

import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.config import get_settings

TEST_DATABASE = "stet_test"


def _use_test_database() -> None:
    main_url = make_url(get_settings().database_url)
    test_url = main_url.set(database=TEST_DATABASE)
    admin = create_engine(main_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    admin.dispose()
    # No test may spend your Claude plan.
    os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
    os.environ["STET_DATABASE_URL"] = test_url.render_as_string(hide_password=False)
    get_settings.cache_clear()


_use_test_database()

from fastapi.testclient import TestClient  # noqa: E402

from app.db.engine import create_all_tables, get_engine, get_session_factory  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.main import app  # noqa: E402
from app.seeding.seed import seed_database  # noqa: E402

_TABLES = ", ".join(table.name for table in Base.metadata.sorted_tables)


def empty_database() -> None:
    engine = get_engine()
    assert engine.url.database == TEST_DATABASE
    create_all_tables()
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {_TABLES} RESTART IDENTITY CASCADE"))


@pytest.fixture
def empty_db():
    """A session on an empty database."""
    empty_database()
    with get_session_factory()() as session:
        yield session


@pytest.fixture
def db(empty_db):
    """A session on a freshly seeded database."""
    seed_database(empty_db)
    return empty_db


@pytest.fixture
def client(db):
    return TestClient(app)
