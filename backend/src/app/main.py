from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.database import get_engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Make the engine before the first request, and close its connections when the app stops."""
    # Without a valid DATABASE_URL this raises, and the app does not start.
    engine = get_engine()
    yield
    engine.dispose()
    get_engine.cache_clear()


app = FastAPI(title="stillwater", lifespan=lifespan)
app.include_router(api_router)
