from collections.abc import Callable

import httpx2
from fastapi.testclient import TestClient


def test_me_returns_the_email_and_the_name_of_the_signed_in_user(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.get("/api/v1/me")

    assert response.status_code == 200
    # Only these two fields. The other values in the cookie are not for the client.
    assert response.json() == {"email": "ada@example.com", "name": "Ada Lovelace"}


def test_me_answers_401_when_nobody_is_signed_in(browser: TestClient) -> None:
    response = browser.get("/api/v1/me")

    assert response.status_code == 401
