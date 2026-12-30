from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlmodel import Session, create_engine

from app.database import get_session
from app.main import app


def test_health_answers_ok(client: TestClient) -> None:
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
