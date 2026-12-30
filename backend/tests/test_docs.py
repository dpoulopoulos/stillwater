import pytest
from fastapi.testclient import TestClient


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
