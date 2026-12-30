import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import select

from app.database import SessionDep, get_engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Make the engine before the first request, and close its connections when the app stops."""
    # Without a valid DATABASE_URL this raises, and the app does not start.
    engine = get_engine()
    yield
    engine.dispose()
    get_engine.cache_clear()


app = FastAPI(title="stillwater", lifespan=lifespan)


@app.get("/health")
def health(session: SessionDep) -> dict[str, str]:
    """Report that the app is up and that the database answers."""
    try:
        session.exec(select(1))
    except SQLAlchemyError as error:
        logger.exception("The database check failed.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The database does not answer.",
        ) from error
    return {"status": "ok"}
