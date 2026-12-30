import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app

# Without a DATABASE_URL, the tests use the database that `docker compose up db` starts.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://stillwater:stillwater@localhost:5432/stillwater")
# A sample value, so the tests need no real secret.
os.environ.setdefault("SESSION_SECRET", "a-sample-secret-only-for-the-tests")


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Give a test a client that talks to the app."""
    with TestClient(app) as test_client:
        yield test_client
