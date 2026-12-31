import uuid

import pytest
from sqlmodel import Session

from app.database import get_engine
from app.models.user import User
from app.repositories.base import BaseRepository


def test_save_writes_the_row_and_does_not_commit(
    session: Session, google_issuer: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_commit() -> None:
        raise AssertionError("A repository must not commit.")

    monkeypatch.setattr(session, "commit", no_commit)
    repository = BaseRepository(session, User)

    user = repository.save(User(issuer=google_issuer, subject="1234", email="ada@example.com"))

    # The row is in the transaction of the session, so the session reads it from the database.
    session.expire_all()
    assert repository.get_by_id(user.id) == user
    # A second connection sees only the data that a commit made final.
    with Session(get_engine()) as other_session:
        assert other_session.get(User, user.id) is None


def test_add_does_not_write_the_row_before_a_flush(session: Session, google_issuer: str) -> None:
    repository = BaseRepository(session, User)
    user = User(issuer=google_issuer, subject="1234", email="ada@example.com")

    repository.add(user)

    assert user in session.new
    session.flush()
    assert user not in session.new


def test_get_by_id_gives_nothing_for_an_unknown_id(session: Session) -> None:
    assert BaseRepository(session, User).get_by_id(uuid.uuid4()) is None
