import asyncio
import uuid
from email.message import EmailMessage

import fastgate
import pytest
from fastapi import BackgroundTasks
from sqlmodel import Session, select

from app.default_categories import default_categories
from app.exceptions import EmailInUseError, EmailNotVerifiedError
from app.models.category import Category, CategoryKind
from app.models.user import User
from app.services.user import UserService
from app.welcome import WELCOME_SUBJECT
from tests.email_parts import text_of


def rows_of(session: Session, signed_in: fastgate.User) -> list[User]:
    """Give each row of the person, as the database has it."""
    session.expire_all()
    statement = select(User).where(User.issuer == signed_in.issuer, User.subject == signed_in.id)
    return list(session.exec(statement).all())


def categories_of(session: Session, user: User) -> list[Category]:
    """Give each category of the user, as the database has it."""
    session.expire_all()
    return list(session.exec(select(Category).where(Category.user_id == user.id)).all())


def names_of(categories: list[Category]) -> set[tuple[str, CategoryKind, str | None]]:
    """Give the name, the kind, and the name of the parent of each category."""
    names: dict[uuid.UUID | None, str] = {category.id: category.name for category in categories}
    return {(category.name, category.kind, names.get(category.parent_id)) for category in categories}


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

    # The email is different too, because one email is for one user.
    other = user_service.get_or_create(
        ada.model_copy(update={"issuer": "https://login.example.com", "email": "ada@login.example.com"})
    )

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


@pytest.mark.parametrize("email", ["grace@example.com", "Grace@Example.COM"])
def test_a_first_sign_in_with_the_email_of_a_different_user_makes_no_row(
    session: Session, user_service: UserService, ada: fastgate.User, grace: fastgate.User, email: str
) -> None:
    user_service.get_or_create(grace)
    signed_in = ada.model_copy(update={"email": email})

    with pytest.raises(EmailInUseError):
        user_service.get_or_create(signed_in)

    assert rows_of(session, signed_in) == []
    (row,) = rows_of(session, grace)
    assert row.email == "grace@example.com"


def test_a_first_sign_in_with_the_email_of_a_different_user_sends_no_welcome_email(
    user_service: UserService,
    ada: fastgate.User,
    grace: fastgate.User,
    background_tasks: BackgroundTasks,
    outbox: list[EmailMessage],
) -> None:
    user_service.get_or_create(grace)

    with pytest.raises(EmailInUseError):
        user_service.get_or_create(ada.model_copy(update={"email": "grace@example.com"}))

    # Only the first person gets a welcome email.
    run(background_tasks)
    assert [message["To"] for message in outbox] == ["grace@example.com"]


@pytest.mark.parametrize("email", ["grace@example.com", "Grace@Example.COM"])
def test_a_known_user_cannot_get_the_email_of_a_different_user(
    session: Session, user_service: UserService, ada: fastgate.User, grace: fastgate.User, email: str
) -> None:
    user_service.get_or_create(grace)
    user_service.get_or_create(ada)

    with pytest.raises(EmailInUseError):
        user_service.get_or_create(ada.model_copy(update={"email": email, "name": "Ada King"}))

    # The name in the same sign-in does not change too.
    (row,) = rows_of(session, ada)
    assert (row.email, row.name) == ("ada@example.com", "Ada Lovelace")


def test_a_known_user_can_change_the_case_of_the_letters_of_their_email(
    session: Session, user_service: UserService, ada: fastgate.User
) -> None:
    user_service.get_or_create(ada)

    user_service.get_or_create(ada.model_copy(update={"email": "Ada@Example.com"}))

    session.rollback()
    (row,) = rows_of(session, ada)
    assert row.email == "Ada@Example.com"


def test_the_service_works_after_it_refuses_an_email(
    session: Session, user_service: UserService, ada: fastgate.User, grace: fastgate.User
) -> None:
    user_service.get_or_create(grace)
    with pytest.raises(EmailInUseError):
        user_service.get_or_create(ada.model_copy(update={"email": "grace@example.com"}))

    # The session is not broken, so the same person can sign in with a free email.
    user = user_service.get_or_create(ada)

    assert rows_of(session, ada) == [user]


def test_the_first_sign_in_gives_the_default_set_of_categories(
    session: Session, user_service: UserService, ada: fastgate.User
) -> None:
    user = user_service.get_or_create(ada)

    categories = categories_of(session, user)
    assert len(categories) == len(default_categories(user.id))
    assert names_of(categories) == names_of(default_categories(user.id))


def test_the_service_commits_the_default_set_with_the_new_row(
    session: Session, user_service: UserService, ada: fastgate.User
) -> None:
    user = user_service.get_or_create(ada)

    # A rollback removes only the changes after the last commit.
    session.rollback()
    assert len(categories_of(session, user)) == len(default_categories(user.id))


def test_a_second_sign_in_gives_no_second_set(session: Session, user_service: UserService, ada: fastgate.User) -> None:
    user_service.get_or_create(ada)

    user = user_service.get_or_create(ada)

    assert len(categories_of(session, user)) == len(default_categories(user.id))


def test_each_person_gets_a_set_of_their_own(
    session: Session, user_service: UserService, ada: fastgate.User, grace: fastgate.User
) -> None:
    first = user_service.get_or_create(ada)
    second = user_service.get_or_create(grace)

    assert (
        len(categories_of(session, first)) == len(categories_of(session, second)) == len(default_categories(first.id))
    )


def test_the_second_of_two_parallel_first_requests_gives_no_second_set(
    session: Session, user_service: UserService, late_user_service: UserService, ada: fastgate.User
) -> None:
    user_service.get_or_create(ada)

    user = late_user_service.get_or_create(ada)

    # Only the request that made the row gives the set.
    assert len(categories_of(session, user)) == len(default_categories(user.id))


def test_a_sign_in_that_cannot_give_the_default_set_makes_no_row(
    session: Session, user_service_without_categories: UserService, ada: fastgate.User
) -> None:
    with pytest.raises(RuntimeError, match="did not write the categories"):
        user_service_without_categories.get_or_create(ada)

    # The row and the set are in one transaction. The request ends with a rollback, as here.
    session.rollback()
    assert rows_of(session, ada) == []


def test_a_sign_in_that_cannot_give_the_default_set_sends_no_welcome_email(
    user_service_without_categories: UserService,
    ada: fastgate.User,
    background_tasks: BackgroundTasks,
    outbox: list[EmailMessage],
) -> None:
    with pytest.raises(RuntimeError, match="did not write the categories"):
        user_service_without_categories.get_or_create(ada)

    run(background_tasks)
    assert outbox == []
