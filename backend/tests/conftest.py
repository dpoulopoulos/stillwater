import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

# The app reads its settings when Python imports it, so the values must be there first.
# Without a DATABASE_URL, the tests use the database that `docker compose up db` starts.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://stillwater:stillwater@localhost:5432/stillwater")
# A sample value, so the tests need no real secret.
os.environ.setdefault("SESSION_SECRET", "a-sample-secret-only-for-the-tests")
# Sample values of a Google client, so the tests need no real client. No test connects to Google,
# so a real value from the shell has no use. These values replace it, and each test gets the same ones.
os.environ["GOOGLE_CLIENT_ID"] = "sample-client-id.apps.googleusercontent.com"
os.environ["GOOGLE_CLIENT_SECRET"] = "sample-client-secret"
os.environ["GOOGLE_REDIRECT_URI"] = "http://localhost:8000/api/auth/google/callback"

from app.main import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Give a test a client that talks to the app."""
    with TestClient(app) as test_client:
        yield test_client
