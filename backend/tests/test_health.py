from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlalchemy import NullPool
from sqlmodel import Session, create_engine, func, select

from app.database import get_session
from app.main import app
from app.settings import get_settings


def test_health_answers_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_answers_ok_after_the_database_drops_the_connection(client: TestClient) -> None:
    assert client.get("/health").status_code == 200

    # The pool holds the connection that /health used, so the next session of the app gets the same one.
    for session in get_session():
        app_pid = session.exec(select(func.pg_backend_pid())).one()

    # End that connection only, because the database can have other clients. The call waits until it is gone.
    engine = create_engine(get_settings().database_url, poolclass=NullPool)
    with Session(engine) as session:
        assert session.exec(select(func.pg_terminate_backend(app_pid, 5000))).one()

    response = client.get("/health")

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
        response = client.get("/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "The database does not answer."}
