import logging
from collections.abc import Callable
from email.message import EmailMessage

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.default_categories import default_categories
from app.exceptions import EmailInUseError, EmailNotVerifiedError
from app.models.category import Category
from app.models.user import User
from app.welcome import WELCOME_SUBJECT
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


def test_the_first_request_of_a_person_gives_the_default_set_of_categories(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()

    browser.get("/api/v1/me")
    browser.get("/api/v1/me")

    (user,) = users_in(session)
    # One set, also after a second request.
    categories = session.exec(select(Category).where(Category.user_id == user.id)).all()
    assert len(categories) == len(default_categories(user.id))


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


def test_me_answers_409_when_a_different_user_has_the_email(
    browser: TestClient, google: FakeGoogle, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()
    first = browser.get("/api/v1/me").json()
    browser.post("/api/auth/google/logout")
    # The address of the first person is now the address of a different person at Google.
    google.person.update({"sub": "google-user-2", "email": "Ada@Example.com", "name": "Ada Byron"})
    sign_in()

    response = browser.get("/api/v1/me")

    assert response.status_code == 409
    assert response.json() == {"detail": EmailInUseError().message}
    # The second person has no row, and the row of the first person did not change.
    assert session.exec(select(User).where(User.subject == "google-user-2")).all() == []
    (user,) = users_in(session)
    assert (str(user.id), user.email, user.name) == (first["id"], "ada@example.com", "Ada Lovelace")


def test_me_answers_401_after_the_sign_out(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    sign_in()
    assert browser.get("/api/v1/me").status_code == 200

    browser.post("/api/auth/google/logout")

    assert browser.get("/api/v1/me").status_code == 401


def test_me_answers_401_when_nobody_is_signed_in(browser: TestClient) -> None:
    response = browser.get("/api/v1/me")

    assert response.status_code == 401


def test_the_first_request_of_a_new_user_sends_one_welcome_email(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], outbox: list[EmailMessage]
) -> None:
    sign_in()

    browser.get("/api/v1/me")

    [message] = outbox
    assert message["To"] == "ada@example.com"
    assert message["Subject"] == WELCOME_SUBJECT


def test_a_known_user_gets_no_second_welcome_email(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], outbox: list[EmailMessage]
) -> None:
    sign_in()
    browser.get("/api/v1/me")

    # The same sign-in, and then a new one.
    browser.get("/api/v1/me")
    browser.post("/api/auth/google/logout")
    sign_in()
    browser.get("/api/v1/me")

    assert len(outbox) == 1


def test_a_sign_in_with_no_verified_email_gets_no_welcome_email(
    browser: TestClient, google: FakeGoogle, sign_in: Callable[[], httpx2.Response], outbox: list[EmailMessage]
) -> None:
    google.person["email_verified"] = False
    sign_in()

    browser.get("/api/v1/me")

    assert outbox == []


@pytest.mark.usefixtures("no_mail_server")
def test_a_failed_welcome_email_does_not_break_the_request(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    sign_in()

    response = browser.get("/api/v1/me")

    assert response.status_code == 200
    (user,) = users_in(session)
    assert response.json() == {"id": str(user.id), "email": "ada@example.com", "name": "Ada Lovelace"}
    # The error is in the log, with the ID of the user who got no email.
    [record] = [record for record in caplog.records if record.name == "app.welcome"]
    assert record.levelno == logging.ERROR
    assert str(user.id) in record.getMessage()


@pytest.mark.usefixtures("no_mail_server")
def test_a_user_with_a_failed_welcome_email_can_use_the_app(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    first = browser.get("/api/v1/me")

    second = browser.get("/api/v1/me")

    assert second.status_code == 200
    assert second.json() == first.json()
