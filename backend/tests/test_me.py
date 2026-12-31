from collections.abc import Callable

import httpx2
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.exceptions import EmailNotVerifiedError
from app.models.user import User
from tests import fake_google
from tests.fake_google import FakeGoogle


def users_in(session: Session) -> list[User]:
    """Give each row of the person that the fake Google signs in."""
    session.expire_all()
    statement = select(User).where(User.issuer == fake_google.ISSUER, User.subject == "google-user-1")
    return list(session.exec(statement).all())


def test_me_returns_the_saved_user(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()

    response = browser.get("/api/v1/me")

    assert response.status_code == 200
    (user,) = users_in(session)
    # Only these three fields. The other values of the row are not for the client.
    assert response.json() == {"id": str(user.id), "email": "ada@example.com", "name": "Ada Lovelace"}


def test_the_sign_in_alone_makes_no_row(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()

    # The row comes with the first request that needs the user.
    assert users_in(session) == []


def test_each_request_finds_the_same_row(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()
    first = browser.get("/api/v1/me").json()

    second = browser.get("/api/v1/me").json()

    assert second == first
    assert len(users_in(session)) == 1


def test_a_second_sign_in_of_the_same_person_finds_the_same_row(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()
    first = browser.get("/api/v1/me").json()
    browser.post("/api/auth/google/logout")

    sign_in()

    assert browser.get("/api/v1/me").json() == first
    assert len(users_in(session)) == 1


def test_a_new_email_and_a_new_name_from_google_update_the_row(
    browser: TestClient, google: FakeGoogle, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()
    first = browser.get("/api/v1/me").json()
    google.person["email"] = "countess@example.com"
    google.person["name"] = "Ada King"

    sign_in()

    assert browser.get("/api/v1/me").json() == {"id": first["id"], "email": "countess@example.com", "name": "Ada King"}
    (user,) = users_in(session)
    assert (user.email, user.name) == ("countess@example.com", "Ada King")


def test_me_answers_403_when_google_gives_no_email(
    browser: TestClient, google: FakeGoogle, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    del google.person["email"]
    sign_in()

    response = browser.get("/api/v1/me")

    assert response.status_code == 403
    assert response.json() == {"detail": EmailNotVerifiedError().message}
    assert users_in(session) == []


def test_me_answers_403_when_the_email_is_not_verified(
    browser: TestClient, google: FakeGoogle, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    google.person["email_verified"] = False
    sign_in()

    response = browser.get("/api/v1/me")

    assert response.status_code == 403
    assert response.json() == {"detail": EmailNotVerifiedError().message}
    assert users_in(session) == []


def test_me_answers_401_after_the_sign_out(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    sign_in()
    assert browser.get("/api/v1/me").status_code == 200

    browser.post("/api/auth/google/logout")

    assert browser.get("/api/v1/me").status_code == 401


def test_me_answers_401_when_nobody_is_signed_in(browser: TestClient) -> None:
    response = browser.get("/api/v1/me")

    assert response.status_code == 401
