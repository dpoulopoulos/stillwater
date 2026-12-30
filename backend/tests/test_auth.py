from collections.abc import Iterator
from typing import Annotated
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from fastgate import Provider, User, current_user
from pydantic import ValidationError

from app.auth import GOOGLE_ISSUER, google_config
from app.main import create_app
from app.settings import get_settings
from tests import fake_google
from tests.fake_google import FakeGoogle

CLIENT_ID = "sample-client-id.apps.googleusercontent.com"
CLIENT_SECRET = "sample-client-secret"
REDIRECT_URI = "https://testserver/api/auth/google/callback"
SESSION_COOKIE = "__Host-stillwater_session"


@pytest.fixture(autouse=True)
def sample_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Give each test the same sample values, and make it read the settings again."""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", CLIENT_SECRET)
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", REDIRECT_URI)
    monkeypatch.delenv("SESSION_HTTPS_ONLY", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def google() -> FakeGoogle:
    """Give a test a fake Google that knows the client of the app."""
    return FakeGoogle(CLIENT_ID, CLIENT_SECRET)


@pytest.fixture
def browser(google: FakeGoogle) -> TestClient:
    """Give a test a browser for an app that talks to the fake Google.

    The app has one more route, which tells who is signed in.
    """
    app = create_app(Provider(google_config(get_settings()), transport=httpx2.MockTransport(google.handle)))

    @app.get("/who")
    def who(user: Annotated[User, Depends(current_user)]) -> User:
        return user

    # The session cookie is for HTTPS only. Without `with`, the app does not start, so no test needs a database.
    return TestClient(app, base_url="https://testserver", follow_redirects=False)


def sign_in(browser: TestClient, google: FakeGoogle) -> httpx2.Response:
    """Do a full sign-in: the app, then Google, then the app again."""
    to_google = browser.get("/api/auth/google/login")
    back_to_the_app = urlsplit(google.sign_in(to_google.headers["location"]))
    return browser.get(f"{back_to_the_app.path}?{back_to_the_app.query}")


def test_login_sends_the_browser_to_google(browser: TestClient) -> None:
    response = browser.get("/api/auth/google/login")

    assert response.status_code == 302
    location = urlsplit(response.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == fake_google.AUTHORIZATION_URL
    query = {key: values[0] for key, values in parse_qs(location.query).items()}
    assert query["client_id"] == CLIENT_ID
    assert query["redirect_uri"] == REDIRECT_URI
    assert query["response_type"] == "code"
    assert query["scope"].split() == ["openid", "profile", "email"]


def test_nobody_is_signed_in_at_first(browser: TestClient) -> None:
    assert browser.get("/who").status_code == 401


def test_callback_signs_the_person_in(browser: TestClient, google: FakeGoogle) -> None:
    response = sign_in(browser, google)

    # fastgate sends the browser to the home page. The frontend serves that page.
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert SESSION_COOKIE in browser.cookies
    who = browser.get("/who")
    assert who.status_code == 200
    assert who.json() == {
        "id": "google-user-1",
        "issuer": fake_google.ISSUER,
        "email": "ada@example.com",
        "name": "Ada Lovelace",
        "email_verified": True,
    }


def test_callback_refuses_a_browser_that_did_not_start_a_sign_in(browser: TestClient, google: FakeGoogle) -> None:
    response = browser.get("/api/auth/google/callback", params={"code": "code-1", "state": "a-state"})

    assert response.status_code == 400
    assert SESSION_COOKIE not in browser.cookies
    assert fake_google.TOKEN_URL not in google.calls


def test_logout_removes_the_session(browser: TestClient, google: FakeGoogle) -> None:
    sign_in(browser, google)

    response = browser.post("/api/auth/google/logout")

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert SESSION_COOKIE not in browser.cookies
    assert browser.get("/who").status_code == 401


def test_logout_accepts_only_post(browser: TestClient, google: FakeGoogle) -> None:
    sign_in(browser, google)

    # A link on another site can make a GET request, so a GET must not sign the person out.
    response = browser.get("/api/auth/google/logout")

    assert response.status_code == 405
    assert browser.get("/who").status_code == 200


@pytest.mark.parametrize("path", ["/auth/google/login", "/api/v1/auth/google/login", "/api/auth/login"])
def test_sign_in_routes_are_only_below_api_auth_google(browser: TestClient, path: str) -> None:
    # The address of the callback is registered at Google, so it has no version.
    # It has the name of the provider, so a second provider can have routes of its own.
    assert browser.get(path).status_code == 404


def test_fake_google_has_the_issuer_of_google() -> None:
    assert fake_google.ISSUER == GOOGLE_ISSUER


def test_fastgate_variables_do_not_change_the_google_client(
    monkeypatch: pytest.MonkeyPatch, google: FakeGoogle
) -> None:
    # fastgate reads a FASTGATE_ variable in place of an argument that the app does not give.
    monkeypatch.setenv("FASTGATE_ISSUER", "https://other.example.com")
    monkeypatch.setenv("FASTGATE_CLIENT_ID", "an-other-client-id")
    monkeypatch.setenv("FASTGATE_CLIENT_SECRET", "an-other-client-secret")
    monkeypatch.setenv("FASTGATE_REDIRECT_URI", "https://other.example.com/callback")
    monkeypatch.setenv("FASTGATE_SCOPES", '["openid"]')

    config = google_config(get_settings())

    assert config.issuer == GOOGLE_ISSUER
    assert config.client_id == CLIENT_ID
    assert config.client_secret.get_secret_value() == CLIENT_SECRET
    assert config.redirect_uri == REDIRECT_URI
    assert config.scopes == ("openid", "profile", "email")


@pytest.mark.parametrize("variable", ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI"])
def test_app_does_not_start_without_a_value_of_the_google_client(
    monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    monkeypatch.delenv(variable)

    with pytest.raises(ValidationError, match=variable.lower()):
        create_app()


@pytest.mark.parametrize("variable", ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI"])
def test_app_does_not_start_with_an_empty_value_of_the_google_client(
    monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    # This is the state of a new .env file, before a person fills it in.
    monkeypatch.setenv(variable, "")

    with pytest.raises(ValidationError, match=variable.removeprefix("GOOGLE_").lower()):
        create_app()


def test_app_serves_the_sign_in_routes_with_the_provider_from_the_environment() -> None:
    app = create_app()

    paths = app.openapi()["paths"]
    assert {"/api/auth/google/login", "/api/auth/google/callback", "/api/auth/google/logout"} <= paths.keys()
