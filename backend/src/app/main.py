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


def create_app() -> FastAPI:
    """Make the app."""
    app = FastAPI(
        title="stillwater",
        lifespan=lifespan,
        # The docs are below /api too, so the backend uses no path outside /api.
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        swagger_ui_oauth2_redirect_url="/api/docs/oauth2-redirect",
    )
    app.include_router(api_router)
    return app


app = create_app()
