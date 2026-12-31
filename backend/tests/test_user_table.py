import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import DateTime, inspect
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.models.user import User

GOOGLE = "https://accounts.google.com"


def test_the_database_keeps_a_user(session: Session) -> None:
    user = User(issuer=GOOGLE, subject="1234", email="ada@example.com", name="Ada Lovelace")
    session.add(user)
    session.flush()
    user_id = user.id
    # Remove the user from the memory of the session, so the next line reads the row of the database.
    session.expire_all()

    stored = session.exec(select(User).where(User.id == user_id)).one()

    assert isinstance(stored.id, uuid.UUID)
    assert (stored.issuer, stored.subject) == (GOOGLE, "1234")
    assert (stored.email, stored.name) == ("ada@example.com", "Ada Lovelace")
    assert datetime.now(UTC) - stored.created_at < timedelta(minutes=1)


def test_the_database_keeps_the_time_zone_of_created_at(session: Session) -> None:
    columns = {column["name"]: column for column in inspect(session.connection()).get_columns("user")}

    created_at = columns["created_at"]["type"]

    assert isinstance(created_at, DateTime)
    assert created_at.timezone is True


def test_a_user_needs_no_name(session: Session) -> None:
    user = User(issuer=GOOGLE, subject="1234", email="ada@example.com")
    session.add(user)
    session.flush()
    user_id = user.id
    session.expire_all()

    assert session.exec(select(User).where(User.id == user_id)).one().name is None


def test_a_user_needs_an_email(session: Session) -> None:
    # The type check does not permit this user. The database must refuse it too.
    session.add(User(issuer=GOOGLE, subject="1234", email=None))  # type: ignore[arg-type]

    with pytest.raises(IntegrityError, match='"email"'):
        session.flush()


def test_two_users_cannot_have_the_same_issuer_and_subject(session: Session) -> None:
    session.add(User(issuer=GOOGLE, subject="1234", email="ada@example.com"))
    session.flush()
    session.add(User(issuer=GOOGLE, subject="1234", email="grace@example.com"))

    with pytest.raises(IntegrityError, match="uq_user_issuer_subject"):
        session.flush()


def test_two_issuers_can_use_the_same_subject(session: Session) -> None:
    ada = User(issuer=GOOGLE, subject="1234", email="ada@example.com")
    grace = User(issuer="https://login.example.com", subject="1234", email="grace@example.com")
    session.add_all([ada, grace])
    session.flush()

    assert len(session.exec(select(User).where(col(User.id).in_([ada.id, grace.id]))).all()) == 2
