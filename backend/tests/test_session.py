from collections.abc import Iterator

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import create_app
from app.settings import get_settings


@pytest.fixture(autouse=True)
def fresh_settings() -> Iterator[None]:
    """Make each test read the settings again."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def session_cookie_of(app: FastAPI) -> str:
    """Give the Set-Cookie header of a route that writes to the session, in lower case."""

    @app.get("/write")
    def write(request: Request) -> None:
        request.session["key"] = "value"

    # Without `with`, the app does not start, so the test needs no database.
    client = TestClient(app, base_url="https://testserver")
    return client.get("/write").headers["set-cookie"].lower()


def test_session_cookie_is_safe_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SESSION_HTTPS_ONLY", raising=False)

    cookie = session_cookie_of(create_app())

    # A browser accepts the __Host- prefix only from this host, and only on HTTPS.
    assert cookie.startswith("__host-stillwater_session=")
    assert "secure" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


def test_session_cookie_works_on_plain_http_for_local_development(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SESSION_HTTPS_ONLY", "false")

    cookie = session_cookie_of(create_app())

    assert cookie.startswith("stillwater_session=")
    assert "secure" not in cookie
    assert "httponly" in cookie


def test_app_does_not_start_without_the_session_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SESSION_SECRET", raising=False)

    with pytest.raises(ValidationError, match="session_secret"):
        create_app()


def test_app_does_not_start_with_a_short_session_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SESSION_SECRET", "a-short-secret")

    with pytest.raises(ValueError, match="32 or more characters") as raised:
        create_app()

    assert "a-short-secret" not in str(raised.value)
