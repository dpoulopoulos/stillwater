from collections.abc import Callable
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.auth import GOOGLE_ISSUER, google_config
from app.main import create_app
from app.settings import get_settings
from tests import fake_google
from tests.fake_google import FakeGoogle

SESSION_COOKIE = "__Host-stillwater_session"


def test_login_sends_the_browser_to_google(browser: TestClient) -> None:
    response = browser.get("/api/auth/google/login")

    assert response.status_code == 302
    location = urlsplit(response.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == fake_google.AUTHORIZATION_URL
    query = {key: values[0] for key, values in parse_qs(location.query).items()}
    assert query["client_id"] == get_settings().google_client_id
    assert query["redirect_uri"] == get_settings().google_redirect_uri
    assert query["response_type"] == "code"
    assert query["scope"].split() == ["openid", "profile", "email"]


def test_nobody_is_signed_in_at_first(browser: TestClient) -> None:
    assert browser.get("/who").status_code == 401


def test_callback_signs_the_person_in(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    response = sign_in()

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


def test_callback_signs_in_the_person_that_google_names(
    browser: TestClient, google: FakeGoogle, sign_in: Callable[[], httpx2.Response]
) -> None:
    google.person["email"] = "grace@example.com"
    google.person["email_verified"] = False
    del google.person["name"]

    sign_in()

    who = browser.get("/who").json()
    assert (who["email"], who["email_verified"], who["name"]) == ("grace@example.com", False, None)


def test_callback_refuses_a_browser_that_did_not_start_a_sign_in(browser: TestClient, google: FakeGoogle) -> None:
    response = browser.get("/api/auth/google/callback", params={"code": "code-1", "state": "a-state"})

    assert response.status_code == 400
    assert SESSION_COOKIE not in browser.cookies
    assert fake_google.TOKEN_URL not in google.calls


def test_logout_removes_the_session(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    sign_in()

    response = browser.post("/api/auth/google/logout")

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert SESSION_COOKIE not in browser.cookies
    assert browser.get("/who").status_code == 401


def test_logout_accepts_only_post(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    sign_in()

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

    settings = get_settings()
    config = google_config(settings)

    assert config.issuer == GOOGLE_ISSUER
    assert config.client_id == settings.google_client_id
    assert config.client_secret == settings.google_client_secret
    assert config.redirect_uri == settings.google_redirect_uri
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

    # The routes are not in the schema, so ask the app for the path of each one.
    assert app.url_path_for("login") == "/api/auth/google/login"
    assert app.url_path_for("callback") == "/api/auth/google/callback"
    assert app.url_path_for("logout") == "/api/auth/google/logout"
