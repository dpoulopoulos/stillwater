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


def test_delete_removes_the_row_and_does_not_commit(
    session: Session, google_issuer: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = BaseRepository(session, User)
    user = repository.save(User(issuer=google_issuer, subject="1234", email="ada@example.com"))
    user_id = user.id
    # After this commit, a rollback removes only the delete.
    session.commit()

    def no_commit() -> None:
        raise AssertionError("A repository must not commit.")

    monkeypatch.setattr(session, "commit", no_commit)

    repository.delete(user)

    assert repository.get_by_id(user_id) is None
    # The delete is not final, so a rollback brings the row back.
    session.rollback()
    assert repository.get_by_id(user_id) is not None


def test_update_changes_the_given_fields_and_does_not_commit(
    session: Session, google_issuer: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = BaseRepository(session, User)
    user = repository.save(User(issuer=google_issuer, subject="1234", email="ada@example.com", name="Ada"))
    # After this commit, a rollback removes only the update.
    session.commit()

    def no_commit() -> None:
        raise AssertionError("A repository must not commit.")

    monkeypatch.setattr(session, "commit", no_commit)

    updated = repository.update(user, {"email": "countess@example.com", "name": "Ada Lovelace"})

    assert updated is user
    # Remove the user from the memory of the session, so the next lines read the row of the database.
    session.expire_all()
    assert (user.email, user.name) == ("countess@example.com", "Ada Lovelace")
    # The update is not final, so a rollback brings the old values back.
    session.rollback()
    assert (user.email, user.name) == ("ada@example.com", "Ada")


@pytest.mark.parametrize(
    ("values", "email", "name"),
    [
        ({"name": "Ada Lovelace"}, "ada@example.com", "Ada Lovelace"),
        ({"email": "countess@example.com"}, "countess@example.com", "Ada"),
        # A value of `None` is a value. The name of a user can be empty.
        ({"name": None}, "ada@example.com", None),
        ({}, "ada@example.com", "Ada"),
    ],
)
def test_update_keeps_a_field_that_the_values_do_not_have(
    session: Session, google_issuer: str, values: dict[str, str | None], email: str, name: str | None
) -> None:
    repository = BaseRepository(session, User)
    user = repository.save(User(issuer=google_issuer, subject="1234", email="ada@example.com", name="Ada"))

    repository.update(user, values)

    session.expire_all()
    assert (user.issuer, user.subject, user.email, user.name) == (google_issuer, "1234", email, name)


def test_update_refuses_a_field_that_the_table_does_not_have(session: Session, google_issuer: str) -> None:
    repository = BaseRepository(session, User)
    user = repository.save(User(issuer=google_issuer, subject="1234", email="ada@example.com", name="Ada"))

    with pytest.raises(ValueError, match="`User` has no field `nickname`."):
        repository.update(user, {"name": "Ada Lovelace", "nickname": "Countess"})

    # The correct value in the same call does not change the user.
    session.expire_all()
    assert user.name == "Ada"


def test_save_all_writes_each_row_and_does_not_commit(
    session: Session, google_issuer: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_commit() -> None:
        raise AssertionError("A repository must not commit.")

    monkeypatch.setattr(session, "commit", no_commit)
    repository = BaseRepository(session, User)
    ada = User(issuer=google_issuer, subject="1234", email="ada@example.com")
    grace = User(issuer=google_issuer, subject="5678", email="grace@example.com")

    saved = repository.save_all([ada, grace])

    assert saved == [ada, grace]
    # The rows are in the transaction of the session, so the session reads them from the database.
    session.expire_all()
    assert (repository.get_by_id(ada.id), repository.get_by_id(grace.id)) == (ada, grace)
    # A second connection sees only the data that a commit made final.
    with Session(get_engine()) as other_session:
        assert other_session.get(User, ada.id) is None


def test_save_all_accepts_an_empty_list(session: Session) -> None:
    assert BaseRepository(session, User).save_all([]) == []
