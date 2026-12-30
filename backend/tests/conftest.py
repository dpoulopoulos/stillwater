from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Give a test a client that talks to the app."""
    with TestClient(app) as test_client:
        yield test_client
