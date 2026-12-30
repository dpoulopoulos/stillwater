import os
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import NullPool, make_url
from sqlmodel import Session, create_engine, func, select

from app import database
from app.database import get_engine, get_session
from app.main import app
from app.settings import get_database_settings
from tests.silent_proxy import SilentProxy


@pytest.fixture
def proxy(monkeypatch: pytest.MonkeyPatch) -> Iterator[SilentProxy]:
    """Point the app at a proxy in front of the database, with a new engine and short limits."""
    monkeypatch.setattr(database, "CONNECT_TIMEOUT_SECONDS", 2)  # The minimum of psycopg.
    monkeypatch.setattr(database, "ANSWER_TIMEOUT_SECONDS", 1)
    url = make_url(os.environ["DATABASE_URL"])
    assert url.host is not None

    with SilentProxy(url.host, url.port or 5432) as silent_proxy:
        proxy_url = url.set(host="127.0.0.1", port=silent_proxy.port)
        monkeypatch.setenv("DATABASE_URL", proxy_url.render_as_string(hide_password=False))
        get_database_settings.cache_clear()
        get_engine.cache_clear()
        try:
            yield silent_proxy
        finally:
            get_engine().dispose()
            get_engine.cache_clear()
            get_database_settings.cache_clear()


def test_health_answers_ok(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_answers_ok_after_the_database_drops_the_connection(client: TestClient) -> None:
    assert client.get("/api/health").status_code == 200

    # The pool holds the connection that /health used, so the next session of the app gets the same one.
    for session in get_session():
        app_pid = session.exec(select(func.pg_backend_pid())).one()

    # End that connection only, because the database can have other clients. The call waits until it is gone.
    engine = create_engine(get_database_settings().database_url, poolclass=NullPool)
    with Session(engine) as session:
        assert session.exec(select(func.pg_terminate_backend(app_pid, 5000))).one()

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_answers_503_when_the_database_is_down(client: TestClient) -> None:
    # No database listens on port 1, so each connection fails.
    engine = create_engine("postgresql+psycopg://stillwater:stillwater@localhost:1/stillwater")

    def session_without_database() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = session_without_database
    try:
        response = client.get("/api/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "The database does not answer."}


def test_health_answers_503_when_a_new_connection_gets_no_answer(client: TestClient, proxy: SilentProxy) -> None:
    proxy.silent.set()

    start = time.monotonic()
    response = client.get("/api/health")

    assert response.status_code == 503
    assert time.monotonic() - start < 10


def test_health_answers_503_when_a_pooled_connection_gets_no_answer(client: TestClient, proxy: SilentProxy) -> None:
    assert client.get("/api/health").status_code == 200  # The pool now holds a connection.
    proxy.silent.set()

    start = time.monotonic()
    response = client.get("/api/health")

    assert response.status_code == 503
    assert time.monotonic() - start < 10

    proxy.silent.clear()
    assert client.get("/api/health").status_code == 200


def test_health_answers_503_when_the_pool_has_no_free_connection(client: TestClient, proxy: SilentProxy) -> None:
    held = [get_engine().connect() for _ in range(15)]  # The pool size, plus the overflow.
    try:
        start = time.monotonic()
        response = client.get("/api/health")
    finally:
        for connection in held:
            connection.close()

    assert response.status_code == 503
    assert time.monotonic() - start < 10


def test_health_is_not_at_the_root(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 404
