import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import DateTime, inspect
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.models.user import User


def test_the_database_keeps_a_user(session: Session, google_issuer: str) -> None:
    user = User(issuer=google_issuer, subject="1234", email="ada@example.com", name="Ada Lovelace")
    session.add(user)
    session.flush()
    user_id = user.id
    # Remove the user from the memory of the session, so the next line reads the row of the database.
    session.expire_all()

    stored = session.exec(select(User).where(User.id == user_id)).one()

    assert isinstance(stored.id, uuid.UUID)
    assert (stored.issuer, stored.subject) == (google_issuer, "1234")
    assert (stored.email, stored.name) == ("ada@example.com", "Ada Lovelace")
    assert datetime.now(UTC) - stored.created_at < timedelta(minutes=1)


def test_the_database_keeps_the_time_zone_of_created_at(session: Session) -> None:
    columns = {column["name"]: column for column in inspect(session.connection()).get_columns("user")}

    created_at = columns["created_at"]["type"]

    assert isinstance(created_at, DateTime)
    assert created_at.timezone is True


def test_a_user_needs_no_name(session: Session, google_issuer: str) -> None:
    user = User(issuer=google_issuer, subject="1234", email="ada@example.com")
    session.add(user)
    session.flush()
    user_id = user.id
    session.expire_all()

    assert session.exec(select(User).where(User.id == user_id)).one().name is None


def test_a_user_needs_an_email(session: Session, google_issuer: str) -> None:
    # The type check does not permit this user. The database must refuse it too.
    session.add(User(issuer=google_issuer, subject="1234", email=None))  # type: ignore[arg-type]

    with pytest.raises(IntegrityError, match='"email"'):
        session.flush()


def test_two_users_cannot_have_the_same_issuer_and_subject(session: Session, google_issuer: str) -> None:
    session.add(User(issuer=google_issuer, subject="1234", email="ada@example.com"))
    session.flush()
    session.add(User(issuer=google_issuer, subject="1234", email="grace@example.com"))

    with pytest.raises(IntegrityError, match="uq_user_issuer_subject"):
        session.flush()


def test_two_issuers_can_use_the_same_subject(session: Session, google_issuer: str) -> None:
    ada = User(issuer=google_issuer, subject="1234", email="ada@example.com")
    grace = User(issuer="https://login.example.com", subject="1234", email="grace@example.com")
    session.add_all([ada, grace])
    session.flush()

    assert len(session.exec(select(User).where(col(User.id).in_([ada.id, grace.id]))).all()) == 2


@pytest.mark.parametrize("email", ["ada@example.com", "ADA@Example.com"])
def test_two_users_cannot_have_the_same_email(session: Session, google_issuer: str, email: str) -> None:
    session.add(User(issuer=google_issuer, subject="1234", email="ada@example.com"))
    session.flush()
    # A different person at Google, with the same email. The case of the letters makes no difference.
    session.add(User(issuer=google_issuer, subject="5678", email=email))

    with pytest.raises(IntegrityError, match="uq_user_email_lower"):
        session.flush()


def test_the_database_keeps_the_capital_letters_of_an_email(session: Session, google_issuer: str) -> None:
    user = User(issuer=google_issuer, subject="1234", email="Ada.Lovelace@Example.com")
    session.add(user)
    session.flush()
    user_id = user.id
    session.expire_all()

    # The unique rule compares the emails in lowercase, and does not change them.
    assert session.exec(select(User).where(User.id == user_id)).one().email == "Ada.Lovelace@Example.com"
