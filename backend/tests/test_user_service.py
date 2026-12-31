import asyncio
from email.message import EmailMessage

import fastgate
import pytest
from fastapi import BackgroundTasks
from sqlmodel import Session, select

from app.exceptions import EmailNotVerifiedError
from app.models.user import User
from app.services.user import UserService
from app.welcome import WELCOME_SUBJECT
from tests.email_parts import text_of


def rows_of(session: Session, signed_in: fastgate.User) -> list[User]:
    """Give each row of the person, as the database has it."""
    session.expire_all()
    statement = select(User).where(User.issuer == signed_in.issuer, User.subject == signed_in.id)
    return list(session.exec(statement).all())


def run(background_tasks: BackgroundTasks) -> None:
    """Run the tasks, as FastAPI does after the answer of a request goes out."""
    asyncio.run(background_tasks())


def test_the_first_sign_in_makes_one_row(session: Session, user_service: UserService, ada: fastgate.User) -> None:
    user = user_service.get_or_create(ada)

    assert rows_of(session, ada) == [user]
    assert (user.issuer, user.subject) == (ada.issuer, ada.id)
    assert (user.email, user.name) == ("ada@example.com", "Ada Lovelace")


def test_the_service_commits_the_new_row(session: Session, user_service: UserService, ada: fastgate.User) -> None:
    user = user_service.get_or_create(ada)

    # A rollback removes only the changes after the last commit.
    session.rollback()
    assert rows_of(session, ada) == [user]


def test_a_second_sign_in_gives_the_same_row(session: Session, user_service: UserService, ada: fastgate.User) -> None:
    first = user_service.get_or_create(ada)

    second = user_service.get_or_create(ada)

    assert second.id == first.id
    assert len(rows_of(session, ada)) == 1


def test_the_same_subject_at_another_issuer_is_another_user(
    session: Session, user_service: UserService, ada: fastgate.User
) -> None:
    user = user_service.get_or_create(ada)

    other = user_service.get_or_create(ada.model_copy(update={"issuer": "https://login.example.com"}))

    assert other.id != user.id


def test_a_new_email_and_a_new_name_update_the_row(
    session: Session, user_service: UserService, ada: fastgate.User
) -> None:
    first = user_service.get_or_create(ada)

    user_service.get_or_create(ada.model_copy(update={"email": "countess@example.com", "name": "Ada King"}))

    session.rollback()
    (row,) = rows_of(session, ada)
    assert row.id == first.id
    assert (row.email, row.name) == ("countess@example.com", "Ada King")


def test_a_name_that_google_no_longer_sends_becomes_empty(
    session: Session, user_service: UserService, ada: fastgate.User
) -> None:
    user_service.get_or_create(ada)

    user_service.get_or_create(ada.model_copy(update={"name": None}))

    session.rollback()
    (row,) = rows_of(session, ada)
    assert row.name is None


@pytest.mark.parametrize(
    "changes",
    [
        {"email": None},
        {"email_verified": False},
        # Google did not say that the email is verified.
        {"email_verified": None},
    ],
)
def test_a_sign_in_with_no_verified_email_makes_no_row(
    session: Session, user_service: UserService, ada: fastgate.User, changes: dict[str, object]
) -> None:
    signed_in = ada.model_copy(update=changes)

    with pytest.raises(EmailNotVerifiedError):
        user_service.get_or_create(signed_in)

    assert rows_of(session, signed_in) == []


def test_an_email_that_is_no_longer_verified_does_not_reach_the_row(
    session: Session, user_service: UserService, ada: fastgate.User
) -> None:
    user_service.get_or_create(ada)

    with pytest.raises(EmailNotVerifiedError):
        user_service.get_or_create(ada.model_copy(update={"email": "eve@example.com", "email_verified": False}))

    (row,) = rows_of(session, ada)
    assert row.email == "ada@example.com"


def test_the_second_of_two_parallel_first_requests_gives_the_row_of_the_first(
    session: Session, user_service: UserService, late_user_service: UserService, ada: fastgate.User
) -> None:
    first = user_service.get_or_create(ada)

    second = late_user_service.get_or_create(ada)

    assert second.id == first.id
    assert len(rows_of(session, ada)) == 1


def test_the_first_sign_in_sends_one_welcome_email(
    user_service: UserService, ada: fastgate.User, background_tasks: BackgroundTasks, outbox: list[EmailMessage]
) -> None:
    user_service.get_or_create(ada)

    run(background_tasks)
    [message] = outbox
    assert message["To"] == "ada@example.com"
    assert message["Subject"] == WELCOME_SUBJECT
    assert text_of(message).startswith("Hello Ada Lovelace,")


def test_the_service_does_not_wait_for_the_welcome_email(
    user_service: UserService, ada: fastgate.User, outbox: list[EmailMessage]
) -> None:
    user_service.get_or_create(ada)

    # The email is a background task, and no task ran. FastAPI runs it after the answer goes out.
    assert outbox == []


def test_a_second_sign_in_sends_no_welcome_email(
    user_service: UserService, ada: fastgate.User, background_tasks: BackgroundTasks, outbox: list[EmailMessage]
) -> None:
    user_service.get_or_create(ada)

    user_service.get_or_create(ada)

    run(background_tasks)
    assert len(outbox) == 1


def test_a_new_email_of_a_known_user_sends_no_welcome_email(
    user_service: UserService, ada: fastgate.User, background_tasks: BackgroundTasks, outbox: list[EmailMessage]
) -> None:
    user_service.get_or_create(ada)

    user_service.get_or_create(ada.model_copy(update={"email": "countess@example.com"}))

    run(background_tasks)
    assert [message["To"] for message in outbox] == ["ada@example.com"]


def test_a_sign_in_with_no_verified_email_sends_no_welcome_email(
    user_service: UserService, ada: fastgate.User, background_tasks: BackgroundTasks, outbox: list[EmailMessage]
) -> None:
    with pytest.raises(EmailNotVerifiedError):
        user_service.get_or_create(ada.model_copy(update={"email_verified": False}))

    run(background_tasks)
    assert outbox == []


def test_the_second_of_two_parallel_first_requests_sends_no_welcome_email(
    user_service: UserService,
    late_user_service: UserService,
    ada: fastgate.User,
    background_tasks: BackgroundTasks,
    outbox: list[EmailMessage],
) -> None:
    user_service.get_or_create(ada)

    late_user_service.get_or_create(ada)

    # The two services have the same list of tasks. Only the request that made the row sends the email.
    run(background_tasks)
    assert len(outbox) == 1
