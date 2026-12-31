import pytest
from sqlmodel import Session

from app.models.user import User
from app.repositories.user import UserRepository


def test_get_by_issuer_and_subject_gives_the_user(session: Session, google_issuer: str) -> None:
    repository = UserRepository(session)
    user = repository.save(User(issuer=google_issuer, subject="1234", email="ada@example.com"))

    assert repository.get_by_issuer_and_subject(google_issuer, "1234") == user


def test_get_by_issuer_and_subject_gives_nothing_for_an_unknown_person(session: Session, google_issuer: str) -> None:
    assert UserRepository(session).get_by_issuer_and_subject(google_issuer, "1234") is None


def test_get_by_issuer_and_subject_needs_the_two_values_to_agree(session: Session, google_issuer: str) -> None:
    repository = UserRepository(session)
    repository.save(User(issuer=google_issuer, subject="1234", email="ada@example.com"))

    # The same subject at another issuer is another person.
    assert repository.get_by_issuer_and_subject("https://login.example.com", "1234") is None
    assert repository.get_by_issuer_and_subject(google_issuer, "5678") is None


def test_get_by_email_gives_the_user(session: Session, stored_ada: User, stored_grace: User) -> None:
    assert UserRepository(session).get_by_email("grace@example.com") == stored_grace


@pytest.mark.parametrize("email", ["ADA@EXAMPLE.COM", "Ada@Example.com", "ada@example.com"])
def test_get_by_email_ignores_the_case_of_the_letters(session: Session, stored_ada: User, email: str) -> None:
    assert UserRepository(session).get_by_email(email) == stored_ada


def test_get_by_email_finds_an_email_that_the_database_has_with_capital_letters(
    session: Session, google_issuer: str
) -> None:
    repository = UserRepository(session)
    user = repository.save(User(issuer=google_issuer, subject="1234", email="Ada.Lovelace@Example.com"))

    assert repository.get_by_email("ada.lovelace@example.com") == user


def test_get_by_email_gives_nothing_for_an_unknown_email(session: Session, stored_ada: User) -> None:
    assert UserRepository(session).get_by_email("nobody@example.com") is None


@pytest.mark.parametrize("email", ["ada", "%", "ada@example.co_", "a%@example.com"])
def test_get_by_email_needs_the_complete_email(session: Session, stored_ada: User, email: str) -> None:
    # The search is not a pattern. A part of an email, or a wildcard of SQL, finds nobody.
    assert UserRepository(session).get_by_email(email) is None
