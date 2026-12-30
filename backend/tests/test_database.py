import pytest
from psycopg.errors import QueryCanceled
from sqlalchemy.exc import OperationalError
from sqlmodel import text

from app.database import get_engine


def test_postgres_stops_a_slow_query() -> None:
    with get_engine().connect() as connection, pytest.raises(OperationalError) as error:
        connection.execute(text("SELECT pg_sleep(10)"))

    assert isinstance(error.value.orig, QueryCanceled)
