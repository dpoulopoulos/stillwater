from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine
from sqlmodel import Session, create_engine

from app.settings import get_settings


@lru_cache
def get_engine() -> Engine:
    """Make the engine one time, at the first use. The engine holds the connections to Postgres."""
    # The engine tests a connection before each use, so a restart of Postgres does not break the app.
    return create_engine(get_settings().database_url, pool_pre_ping=True)


def get_session() -> Iterator[Session]:
    """Give a request its own session, and close the session when the request ends."""
    with Session(get_engine()) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
