import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import DateTime, inspect
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.models.account import Account, AccountMember, AccountRole, AccountType
from app.models.user import User


def test_the_database_keeps_a_member(session: Session, account: Account, stored_ada: User) -> None:
    member = AccountMember(account_id=account.id, user_id=stored_ada.id, role=AccountRole.OWNER)
    session.add(member)
    session.flush()
    member_id = member.id
    # Remove the member from the memory of the session, so the next line reads the row of the database.
    session.expire_all()

    stored = session.exec(select(AccountMember).where(AccountMember.id == member_id)).one()

    assert isinstance(stored.id, uuid.UUID)
    assert (stored.account_id, stored.user_id, stored.role) == (account.id, stored_ada.id, AccountRole.OWNER)
    assert datetime.now(UTC) - stored.created_at < timedelta(minutes=1)


def test_the_database_keeps_the_time_zone_of_created_at(session: Session) -> None:
    columns = {column["name"]: column for column in inspect(session.connection()).get_columns("account_member")}

    created_at = columns["created_at"]["type"]

    assert isinstance(created_at, DateTime)
    assert created_at.timezone is True


@pytest.mark.parametrize("role", AccountRole)
def test_the_database_accepts_each_role_of_the_list(
    session: Session, account: Account, stored_ada: User, role: AccountRole
) -> None:
    member = AccountMember(account_id=account.id, user_id=stored_ada.id, role=role)
    session.add(member)
    session.flush()
    member_id = member.id
    session.expire_all()

    assert session.exec(select(AccountMember).where(AccountMember.id == member_id)).one().role == role


def test_the_database_refuses_a_role_that_is_not_in_the_list(
    session: Session, account: Account, stored_ada: User
) -> None:
    # The type check does not permit this member. The database must refuse it too.
    session.add(AccountMember(account_id=account.id, user_id=stored_ada.id, role="admin"))  # type: ignore[arg-type]

    with pytest.raises(IntegrityError, match="ck_account_member_role_valid"):
        session.flush()


def test_a_person_cannot_have_two_roles_for_one_account(session: Session, account: Account, stored_ada: User) -> None:
    session.add(AccountMember(account_id=account.id, user_id=stored_ada.id, role=AccountRole.OWNER))
    session.flush()
    session.add(AccountMember(account_id=account.id, user_id=stored_ada.id, role=AccountRole.READER))

    with pytest.raises(IntegrityError, match="uq_account_member_account_id_user_id"):
        session.flush()


def test_two_people_can_use_one_account(
    session: Session, account: Account, stored_ada: User, stored_grace: User
) -> None:
    session.add(AccountMember(account_id=account.id, user_id=stored_ada.id, role=AccountRole.OWNER))
    session.add(AccountMember(account_id=account.id, user_id=stored_grace.id, role=AccountRole.READER))
    session.flush()

    members = session.exec(select(AccountMember).where(AccountMember.account_id == account.id)).all()

    assert {member.user_id for member in members} == {stored_ada.id, stored_grace.id}


def test_a_person_can_use_two_accounts(session: Session, account: Account, stored_ada: User) -> None:
    savings = Account(name="Rainy day", type=AccountType.SAVINGS, currency="EUR")
    session.add(savings)
    session.flush()
    session.add(AccountMember(account_id=account.id, user_id=stored_ada.id, role=AccountRole.OWNER))
    session.add(AccountMember(account_id=savings.id, user_id=stored_ada.id, role=AccountRole.WRITER))
    session.flush()

    members = session.exec(select(AccountMember).where(AccountMember.user_id == stored_ada.id)).all()

    assert {member.account_id for member in members} == {account.id, savings.id}


def test_the_members_go_when_their_account_goes(
    session: Session, account: Account, stored_ada: User, stored_grace: User
) -> None:
    account_id = account.id
    session.add(AccountMember(account_id=account_id, user_id=stored_ada.id, role=AccountRole.OWNER))
    session.add(AccountMember(account_id=account_id, user_id=stored_grace.id, role=AccountRole.READER))
    session.flush()

    session.delete(account)
    session.flush()
    session.expire_all()

    assert session.exec(select(AccountMember).where(AccountMember.account_id == account_id)).all() == []
    # The users stay.
    assert len(session.exec(select(User).where(col(User.id).in_([stored_ada.id, stored_grace.id]))).all()) == 2


def test_the_database_keeps_a_user_who_is_a_member(session: Session, account: Account, stored_ada: User) -> None:
    session.add(AccountMember(account_id=account.id, user_id=stored_ada.id, role=AccountRole.OWNER))
    session.flush()
    # The column has no delete rule, so the database refuses to remove the user.
    session.delete(stored_ada)

    with pytest.raises(IntegrityError, match="fk_account_member_user_id_user"):
        session.flush()


def test_a_member_needs_an_account_that_is_in_the_database(session: Session, stored_ada: User) -> None:
    session.add(AccountMember(account_id=uuid.uuid4(), user_id=stored_ada.id, role=AccountRole.OWNER))

    with pytest.raises(IntegrityError, match="fk_account_member_account_id_account"):
        session.flush()


def test_a_member_needs_a_user_who_is_in_the_database(session: Session, account: Account, user_id: uuid.UUID) -> None:
    session.add(AccountMember(account_id=account.id, user_id=user_id, role=AccountRole.OWNER))

    with pytest.raises(IntegrityError, match="fk_account_member_user_id_user"):
        session.flush()


def test_the_database_has_an_index_on_the_user_of_a_member(session: Session) -> None:
    indexes = {index["name"]: index for index in inspect(session.connection()).get_indexes("account_member")}

    assert indexes["ix_account_member_user_id"]["column_names"] == ["user_id"]
