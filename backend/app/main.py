"""Stet API.

Serves under /api. In the container nginx serves the front end and passes /api/
to this process. To run it alone:

    cd backend && uvicorn app.main:app --reload --port 8001
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict

from fastapi import FastAPI

from app.db.engine import create_all_tables, dispose_engine, get_session_factory
from app.routers import backups, decks, export, health, stats, study, terms
from app.seeding.seed import seed_database

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # A failure here stops the process, so Docker restarts the container
    # instead of leaving an app running with no words in it.
    create_all_tables()
    with get_session_factory()() as session:
        logger.info("Seed finished: %s", asdict(seed_database(session)))
    yield
    dispose_engine()


app = FastAPI(
    title="Stet", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json"
)

for module in (health, decks, terms, study, stats, export, backups):
    app.include_router(module.router, prefix="/api")
