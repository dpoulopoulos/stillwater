import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.parametrize("path", ["/api/docs", "/api/redoc", "/api/openapi.json"])
def test_docs_are_below_api(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 200


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_docs_are_not_at_the_root(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 404


def test_docs_page_loads_the_schema_from_below_api(client: TestClient) -> None:
    response = client.get("/api/docs")

    assert "/api/openapi.json" in response.text
    assert "/api/docs/oauth2-redirect" in response.text


def test_the_schema_has_the_data_routes() -> None:
    assert "/api/v1/me" in app.openapi()["paths"]


def test_the_schema_does_not_have_the_sign_in_routes() -> None:
    # The browser goes to these routes. A client that uses `fetch` cannot call them.
    assert [path for path in app.openapi()["paths"] if "/auth/" in path] == []


def test_each_route_that_needs_the_user_tells_the_answers_of_the_sign_in() -> None:
    operations = {
        f"{method.upper()} {path}": operation
        for path, methods in app.openapi()["paths"].items()
        for method, operation in methods.items()
        if path != "/api/health"
    }

    assert operations
    for name, operation in operations.items():
        # Nobody is signed in, the email is not verified, or a different user has the email.
        assert {"401", "403", "409"} <= operation["responses"].keys(), name
