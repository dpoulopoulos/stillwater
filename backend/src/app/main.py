from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastgate import Provider, add_session_middleware, create_router

from app.api.error_handlers import (
    account_exception_mappings,
    add_error_handlers,
    base_exception_mappings,
    category_exception_mappings,
    transaction_exception_mappings,
    user_exception_mappings,
)
from app.api.operation_id import operation_id
from app.api.router import api_router
from app.auth import google_config
from app.database import get_engine
from app.settings import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Make the engine before the first request, and close its connections when the app stops."""
    # Without a valid DATABASE_URL this raises, and the app does not start.
    engine = get_engine()
    yield
    engine.dispose()
    get_engine.cache_clear()


def create_app(google: Provider | None = None) -> FastAPI:
    """Make the app.

    Without a valid SESSION_SECRET, or without the values of the Google client, this raises, and the
    app does not start.

    A test gives its own Google provider, so it needs no connection to Google.
    """
    settings = get_settings()
    if google is None:
        # Google is the only way to sign in. This sends no request to Google.
        google = Provider(google_config(settings))
    app = FastAPI(
        title="stillwater",
        lifespan=lifespan,
        # Each route needs a tag, or this raises.
        generate_unique_id_function=operation_id,
        # The docs are below /api too, so the backend uses no path outside /api.
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        swagger_ui_oauth2_redirect_url="/api/docs/oauth2-redirect",
    )
    # The signed cookie that keeps a person signed in. It has the name of the app,
    # because a browser does not keep the cookies of two ports of one host apart.
    add_session_middleware(
        app,
        secret_key=settings.session_secret.get_secret_value(),
        https_only=settings.session_https_only,
        cookie_name="stillwater",
    )
    app.include_router(api_router)
    # The sign-in routes of Google: login, callback and logout. They have no version, because the
    # address of the callback is registered at Google, and must not change. Each provider has
    # its own prefix, so a second provider can come later.
    # The browser goes to these routes, and each one answers with a redirect. A client that uses
    # `fetch` cannot call them. So they are not in the schema, and the API client has no function for them.
    # fastgate gives its routes no tag, so the tag is here.
    app.include_router(
        create_router(google),
        prefix=f"{api_router.prefix}/auth/google",
        tags=["auth"],
        include_in_schema=False,
    )
    # A service raises one of our errors, and these handlers turn it into an HTTP answer.
    # A feature with its own errors has its own map. Add the map to this list.
    add_error_handlers(
        app,
        [
            base_exception_mappings(),
            user_exception_mappings(),
            account_exception_mappings(),
            category_exception_mappings(),
            transaction_exception_mappings(),
        ],
    )
    return app


app = create_app()
