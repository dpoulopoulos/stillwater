import time
import traceback
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.pool import QueuePool
from sqlmodel import create_engine

from app import database
from app.main import app
from app.settings import get_database_settings


@pytest.fixture(autouse=True)
def fresh_caches() -> Iterator[None]:
    """Make each test read the settings and make the engine again."""
    get_database_settings.cache_clear()
    database.get_engine.cache_clear()
    yield
    get_database_settings.cache_clear()
    database.get_engine.cache_clear()


def test_app_does_not_start_without_the_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValueError, match="database_url"):
        with TestClient(app):
            pass


@pytest.mark.parametrize(
    "database_url",
    [
        "",
        "postgres://user:secret@host:5432/name",
        "postgresql+asyncpg://user:secret@host:5432/name",
        # An unencoded password puts a part of it where the port is.
        "postgresql+psycopg://user:pass@word:secret@host:5432/name",
    ],
)
def test_app_does_not_start_with_a_bad_database_url(monkeypatch: pytest.MonkeyPatch, database_url: str) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)

    with pytest.raises(ValueError, match="DATABASE_URL is not a valid database URL") as raised:
        with TestClient(app):
            pass

    assert "secret" not in "".join(traceback.format_exception(raised.value))


def test_parallel_first_requests_use_one_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    engines: list[Engine] = []

    def slow_create_engine(url: str, **options: Any) -> Engine:
        # The delay lets all the requests arrive before the first engine is ready.
        time.sleep(0.1)
        engines.append(create_engine(url, **options))
        return engines[-1]

    monkeypatch.setattr(database, "create_engine", slow_create_engine)

    with TestClient(app) as client, ThreadPoolExecutor(max_workers=10) as executor:
        responses = list(executor.map(client.get, ["/api/health"] * 10))

    assert [response.status_code for response in responses] == [200] * 10
    assert len(engines) == 1


def test_app_closes_the_connections_when_it_stops() -> None:
    with TestClient(app) as client:
        client.get("/api/health")
        pool = database.get_engine().pool
        assert isinstance(pool, QueuePool)
        assert pool.checkedin() == 1

    assert pool.checkedin() == 0
