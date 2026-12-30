from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated, Any

import psycopg
from fastapi import Depends
from psycopg.abc import PQGen
from sqlalchemy import Dialect, Engine, event
from sqlalchemy.pool import ConnectionPoolEntry
from sqlmodel import Session, create_engine

from app.settings import get_database_settings

# The longest wait for a new connection to Postgres. psycopg does not accept less than 2.
CONNECT_TIMEOUT_SECONDS = 3
# Postgres stops a query that runs longer than this.
STATEMENT_TIMEOUT_SECONDS = 3
# The longest wait for an answer from Postgres. It is longer than the statement timeout, so that a
# healthy server stops a slow query first, and the connection stays in use.
ANSWER_TIMEOUT_SECONDS = 4
# The longest wait for a free connection, when all connections of the pool are in use.
POOL_TIMEOUT_SECONDS = 3


class _Connection(psycopg.Connection[Any]):
    """A connection that does not wait forever for a server that does not answer.

    The other limits do not cover this: connect_timeout ends when the connection is open, and
    statement_timeout needs a server that works.
    """

    def wait[T](self, gen: PQGen[T], interval: float = 0.1, timeout: float | None = None) -> T:
        # psycopg runs each exchange with the server through this method.
        if timeout is not None:
            return super().wait(gen, interval, timeout)
        try:
            return super().wait(gen, interval, ANSWER_TIMEOUT_SECONDS)
        except psycopg.errors._WaitTimeout as error:
            # The state of the connection is unknown. SQLAlchemy discards a closed connection.
            self.close()
            raise psycopg.OperationalError("Postgres did not answer in time.") from error


def _connect(
    dialect: Dialect, record: ConnectionPoolEntry, args: list[Any], params: dict[str, Any]
) -> psycopg.Connection[Any]:
    """Open each connection of the engine with the class above."""
    return _Connection.connect(*args, **params)


@lru_cache
def get_engine() -> Engine:
    """Make the engine one time. The engine holds the connections to Postgres.

    The app makes it at the start, so no two requests can make one each.
    """
    database_url = get_database_settings().database_url
    # The engine tests a connection before each use, so a restart of Postgres does not break the app.
    try:
        engine = create_engine(
            database_url,
            pool_pre_ping=True,
            pool_timeout=POOL_TIMEOUT_SECONDS,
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
    event.listen(engine, "do_connect", _connect)
    return engine


def get_session() -> Iterator[Session]:
    """Give a request its own session, and close the session when the request ends."""
    with Session(get_engine()) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
