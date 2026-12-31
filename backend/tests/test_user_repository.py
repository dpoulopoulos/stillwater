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
