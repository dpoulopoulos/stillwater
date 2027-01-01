import uuid
from collections.abc import Callable

import pytest
from sqlmodel import Session, select

from app.models.account import Account, AccountMember, AccountRole
from app.models.user import User
from app.repositories.account import AccountRepository


def test_list_by_user_gives_each_account_of_the_person_with_the_role(
    session: Session,
    account: Account,
    stored_ada: User,
    add_account: Callable[[str], Account],
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    savings = add_account("Rainy day")
    add_member(account, stored_ada, AccountRole.OWNER)
    add_member(savings, stored_ada, AccountRole.READER)

    accounts = AccountRepository(session).list_by_user(stored_ada.id)

    assert accounts == [(account, AccountRole.OWNER), (savings, AccountRole.READER)]


def test_list_by_user_does_not_give_the_accounts_of_another_person(
    session: Session,
    account: Account,
    stored_ada: User,
    stored_grace: User,
    add_account: Callable[[str], Account],
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    savings = add_account("Rainy day")
    add_member(account, stored_ada, AccountRole.OWNER)
    add_member(savings, stored_grace, AccountRole.OWNER)

    accounts = AccountRepository(session).list_by_user(stored_grace.id)

    assert accounts == [(savings, AccountRole.OWNER)]


def test_list_by_user_gives_an_account_to_each_member_with_their_own_role(
    session: Session,
    account: Account,
    stored_ada: User,
    stored_grace: User,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account, stored_ada, AccountRole.OWNER)
    add_member(account, stored_grace, AccountRole.READER)
    repository = AccountRepository(session)

    assert repository.list_by_user(stored_ada.id) == [(account, AccountRole.OWNER)]
    assert repository.list_by_user(stored_grace.id) == [(account, AccountRole.READER)]


def test_list_by_user_gives_nothing_for_a_person_with_no_accounts(
    session: Session, account: Account, stored_ada: User
) -> None:
    # The account is in the database, but the person is not a member of it.
    assert AccountRepository(session).list_by_user(stored_ada.id) == []


def test_list_by_user_sorts_by_name_and_a_capital_letter_changes_nothing(
    session: Session,
    stored_ada: User,
    add_account: Callable[[str], Account],
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    for name in ["savings", "Cash", "bills"]:
        add_member(add_account(name), stored_ada, AccountRole.OWNER)

    accounts = AccountRepository(session).list_by_user(stored_ada.id)

    # A sort that puts the capital letters first gives "Cash" before "bills".
    assert [account.name for account, _ in accounts] == ["bills", "Cash", "savings"]


def test_get_by_id_and_user_gives_the_account_with_the_role(
    session: Session,
    account: Account,
    stored_ada: User,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account, stored_ada, AccountRole.WRITER)

    found = AccountRepository(session).get_by_id_and_user(account.id, stored_ada.id)

    assert found == (account, AccountRole.WRITER)


def test_get_by_id_and_user_gives_nothing_for_a_person_who_is_not_a_member(
    session: Session,
    account: Account,
    stored_ada: User,
    stored_grace: User,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account, stored_ada, AccountRole.OWNER)

    assert AccountRepository(session).get_by_id_and_user(account.id, stored_grace.id) is None


def test_get_by_id_and_user_gives_nothing_for_an_unknown_account(session: Session, stored_ada: User) -> None:
    assert AccountRepository(session).get_by_id_and_user(uuid.uuid4(), stored_ada.id) is None


def test_get_by_id_and_user_needs_the_two_values_to_agree(
    session: Session,
    account: Account,
    stored_ada: User,
    stored_grace: User,
    add_account: Callable[[str], Account],
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    savings = add_account("Rainy day")
    add_member(account, stored_ada, AccountRole.OWNER)
    add_member(savings, stored_grace, AccountRole.OWNER)
    repository = AccountRepository(session)

    # Each person is a member, but of the other account.
    assert repository.get_by_id_and_user(account.id, stored_grace.id) is None
    assert repository.get_by_id_and_user(savings.id, stored_ada.id) is None


@pytest.mark.parametrize("role", AccountRole)
def test_get_by_id_with_role_gives_the_account_with_the_role_of_a_member(
    session: Session,
    account: Account,
    stored_ada: User,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account, stored_ada, role)

    found = AccountRepository(session).get_by_id_with_role(account.id, stored_ada.id)

    assert found == (account, role)
    assert found is not None
    # A real role, and not the plain text of the database.
    assert isinstance(found[1], AccountRole)


def test_get_by_id_with_role_gives_the_account_with_no_role_for_a_person_who_is_not_a_member(
    session: Session,
    account: Account,
    stored_ada: User,
    stored_grace: User,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    # The role of a different member is not the role of the person.
    add_member(account, stored_grace, AccountRole.OWNER)

    assert AccountRepository(session).get_by_id_with_role(account.id, stored_ada.id) == (account, None)


def test_get_by_id_with_role_gives_nothing_for_an_unknown_account(
    session: Session,
    account: Account,
    stored_ada: User,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    # The person is a member of a different account.
    add_member(account, stored_ada, AccountRole.OWNER)

    assert AccountRepository(session).get_by_id_with_role(uuid.uuid4(), stored_ada.id) is None


def test_get_by_id_with_role_gives_one_account_with_many_members_one_time(
    session: Session,
    account: Account,
    stored_ada: User,
    stored_grace: User,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account, stored_ada, AccountRole.OWNER)
    add_member(account, stored_grace, AccountRole.READER)
    repository = AccountRepository(session)

    assert repository.get_by_id_with_role(account.id, stored_ada.id) == (account, AccountRole.OWNER)
    assert repository.get_by_id_with_role(account.id, stored_grace.id) == (account, AccountRole.READER)


def test_the_repository_gives_real_roles_and_not_plain_text(
    session: Session,
    account: Account,
    stored_ada: User,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account, stored_ada, AccountRole.OWNER)
    repository = AccountRepository(session)
    # Remove the rows from the memory of the session, so the next lines read the rows of the database.
    session.expire_all()

    found = repository.get_by_id_and_user(account.id, stored_ada.id)
    [(_, listed_role)] = repository.list_by_user(stored_ada.id)

    assert found is not None
    assert type(found[1]) is AccountRole
    assert type(listed_role) is AccountRole


def test_delete_removes_the_account_and_its_member_rows(
    session: Session,
    account: Account,
    stored_ada: User,
    stored_grace: User,
    add_account: Callable[[str], Account],
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    savings = add_account("Rainy day")
    add_member(account, stored_ada, AccountRole.OWNER)
    add_member(account, stored_grace, AccountRole.READER)
    add_member(savings, stored_ada, AccountRole.OWNER)
    account_id = account.id
    repository = AccountRepository(session)

    repository.delete(account)

    # Remove the rows from the memory of the session, so the next lines read the rows of the database.
    session.expire_all()
    assert repository.get_by_id(account_id) is None
    assert session.exec(select(AccountMember).where(AccountMember.account_id == account_id)).all() == []
    # The other account of the person stays.
    assert repository.list_by_user(stored_ada.id) == [(savings, AccountRole.OWNER)]
    assert repository.list_by_user(stored_grace.id) == []
