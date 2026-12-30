from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine
from sqlmodel import Session, create_engine

from app.settings import get_settings

# The longest wait for a new connection to Postgres. psycopg does not accept less than 2.
CONNECT_TIMEOUT_SECONDS = 3
# Postgres stops a query that runs longer than this.
STATEMENT_TIMEOUT_SECONDS = 3


@lru_cache
def get_engine() -> Engine:
    """Make the engine one time. The engine holds the connections to Postgres.

    The app makes it at the start, so no two requests can make one each.
    """
    database_url = get_settings().database_url
    # The engine tests a connection before each use, so a restart of Postgres does not break the app.
    try:
        return create_engine(
            database_url,
            pool_pre_ping=True,
            connect_args={
                "connect_timeout": CONNECT_TIMEOUT_SECONDS,
                "options": f"-c statement_timeout={STATEMENT_TIMEOUT_SECONDS}s",
            },
        )
    except Exception as error:
        # The error of SQLAlchemy can show a part of the URL, and so of the password. Do not chain it.
        raise ValueError(
            f"DATABASE_URL is not a valid database URL ({type(error).__name__}). "
            "Use postgresql+psycopg://user:password@host:5432/name."
        ) from None


def get_session() -> Iterator[Session]:
    """Give a request its own session, and close the session when the request ends."""
    with Session(get_engine()) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
