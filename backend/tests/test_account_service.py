import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.exceptions import AccountActionForbiddenError, AccountNotFoundError
from app.models.account import Account, AccountCreate, AccountMember, AccountRole, AccountType, AccountUpdate
from app.models.user import User
from app.rights import AccountAction
from app.services import account as account_service_module
from app.services.account import AccountService


def new_account(name: str = "Everyday") -> AccountCreate:
    """Give the values of a new account, as a client sends them."""
    return AccountCreate(name=name, type=AccountType.CURRENT, currency="EUR")


def test_create_makes_the_account(session: Session, account_service: AccountService, stored_ada: User) -> None:
    created = account_service.create(
        stored_ada, AccountCreate(name="Rainy day", type=AccountType.SAVINGS, currency="JPY")
    )

    session.expire_all()
    row = session.exec(select(Account).where(Account.id == created.id)).one()
    assert (row.name, row.type, row.currency) == ("Rainy day", AccountType.SAVINGS, "JPY")


def test_create_makes_the_person_the_owner(session: Session, account_service: AccountService, stored_ada: User) -> None:
    created = account_service.create(stored_ada, new_account())

    session.expire_all()
    member = session.exec(select(AccountMember).where(AccountMember.account_id == created.id)).one()
    assert (member.user_id, member.role) == (stored_ada.id, AccountRole.OWNER)


def test_create_gives_the_account_as_the_client_sees_it(account_service: AccountService, stored_ada: User) -> None:
    created = account_service.create(stored_ada, new_account())

    assert isinstance(created.id, uuid.UUID)
    assert (created.name, created.type, created.currency) == ("Everyday", AccountType.CURRENT, "EUR")
    assert created.role is AccountRole.OWNER
    assert datetime.now(UTC) - created.created_at < timedelta(minutes=1)


def test_the_service_commits_the_account_and_the_member(
    session: Session, account_service: AccountService, stored_ada: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    # A rollback removes only the changes after the last commit.
    session.rollback()
    assert session.exec(select(Account).where(Account.id == created.id)).one().name == "Everyday"
    assert session.exec(select(AccountMember).where(AccountMember.account_id == created.id)).one()


def test_the_account_and_the_member_are_in_one_transaction(
    session: Session, account_service: AccountService, removed_user: User
) -> None:
    # The database refuses the member row, because it has no row for the user.
    with pytest.raises(IntegrityError, match="fk_account_member_user_id_user"):
        account_service.create(removed_user, new_account("Half made"))

    # The end of a request does this. The account was not final, so it goes too.
    session.rollback()
    assert session.exec(select(Account).where(Account.name == "Half made")).all() == []


def test_a_person_can_make_two_accounts_with_one_name(account_service: AccountService, stored_ada: User) -> None:
    first = account_service.create(stored_ada, new_account())

    second = account_service.create(stored_ada, new_account())

    assert second.id != first.id


def test_list_for_user_gives_the_accounts_of_the_person_in_the_order_of_the_names(
    account_service: AccountService, stored_ada: User
) -> None:
    for name in ["savings", "Cash", "bills"]:
        account_service.create(stored_ada, new_account(name))

    accounts = account_service.list_for_user(stored_ada)

    assert [account.name for account in accounts] == ["bills", "Cash", "savings"]
    assert {account.role for account in accounts} == {AccountRole.OWNER}


def test_list_for_user_does_not_give_the_accounts_of_another_person(
    account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    account_service.create(stored_ada, new_account("Of Ada"))
    of_grace = account_service.create(stored_grace, new_account("Of Grace"))

    assert account_service.list_for_user(stored_grace) == [of_grace]


def test_list_for_user_gives_nothing_for_a_person_with_no_accounts(
    account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    account_service.create(stored_ada, new_account())

    assert account_service.list_for_user(stored_grace) == []


def test_list_for_user_gives_the_role_of_the_person_who_asks(
    account_service: AccountService,
    stored_ada: User,
    stored_grace: User,
    add_account: Callable[[str], Account],
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    shared = add_account("Shared")
    add_member(shared, stored_ada, AccountRole.OWNER)
    add_member(shared, stored_grace, AccountRole.READER)

    [for_ada] = account_service.list_for_user(stored_ada)
    [for_grace] = account_service.list_for_user(stored_grace)

    assert (for_ada.id, for_ada.role) == (shared.id, AccountRole.OWNER)
    assert (for_grace.id, for_grace.role) == (shared.id, AccountRole.READER)


def test_get_gives_the_account_of_a_member(account_service: AccountService, stored_ada: User) -> None:
    created = account_service.create(stored_ada, new_account())

    assert account_service.get(stored_ada, created.id) == created


def test_get_gives_the_role_of_the_person_who_asks(
    account_service: AccountService,
    stored_ada: User,
    stored_grace: User,
    add_account: Callable[[str], Account],
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    shared = add_account("Shared")
    add_member(shared, stored_ada, AccountRole.OWNER)
    add_member(shared, stored_grace, AccountRole.WRITER)

    assert account_service.get(stored_ada, shared.id).role is AccountRole.OWNER
    assert account_service.get(stored_grace, shared.id).role is AccountRole.WRITER


def test_get_refuses_an_account_that_does_not_exist(account_service: AccountService, stored_ada: User) -> None:
    with pytest.raises(AccountNotFoundError):
        account_service.get(stored_ada, uuid.uuid4())


def test_get_refuses_a_person_who_is_not_a_member(
    account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    with pytest.raises(AccountNotFoundError):
        account_service.get(stored_grace, created.id)


def test_a_stranger_cannot_tell_an_account_of_another_person_from_one_that_does_not_exist(
    account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    with pytest.raises(AccountNotFoundError) as of_another_person:
        account_service.get(stored_grace, created.id)
    with pytest.raises(AccountNotFoundError) as not_there:
        account_service.get(stored_grace, uuid.uuid4())

    assert of_another_person.value.message == not_there.value.message


@pytest.mark.parametrize("role", AccountRole)
def test_get_gives_the_account_to_a_member_with_each_role(
    account_service: AccountService,
    stored_ada: User,
    account: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account, stored_ada, role)

    assert account_service.get(stored_ada, account.id).role is role


def test_the_service_asks_the_function_for_the_rights(
    account_service: AccountService, stored_ada: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    created = account_service.create(stored_ada, new_account())
    asked: list[tuple[AccountRole, AccountAction]] = []

    def refuse(role: AccountRole, action: AccountAction) -> bool:
        asked.append((role, action))
        return False

    monkeypatch.setattr(account_service_module, "role_can", refuse)

    # The service does not decide by itself that an owner can read.
    with pytest.raises(AccountActionForbiddenError):
        account_service.get(stored_ada, created.id)
    with pytest.raises(AccountActionForbiddenError):
        account_service.update(stored_ada, created.id, AccountUpdate(name="Rainy day"))
    with pytest.raises(AccountActionForbiddenError):
        account_service.delete(stored_ada, created.id)

    assert asked == [
        (AccountRole.OWNER, AccountAction.READ),
        (AccountRole.OWNER, AccountAction.CHANGE_ACCOUNT),
        (AccountRole.OWNER, AccountAction.DELETE_ACCOUNT),
    ]


def test_update_changes_the_name_and_the_type(
    session: Session, account_service: AccountService, stored_ada: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    account_service.update(stored_ada, created.id, AccountUpdate(name="Rainy day", type=AccountType.SAVINGS))

    session.expire_all()
    row = session.exec(select(Account).where(Account.id == created.id)).one()
    assert (row.name, row.type, row.currency) == ("Rainy day", AccountType.SAVINGS, "EUR")


def test_update_gives_the_changed_account_as_the_client_sees_it(
    account_service: AccountService, stored_ada: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    updated = account_service.update(stored_ada, created.id, AccountUpdate(name="Rainy day", type=AccountType.SAVINGS))

    assert updated == created.model_copy(update={"name": "Rainy day", "type": AccountType.SAVINGS})
    assert account_service.get(stored_ada, created.id) == updated


@pytest.mark.parametrize(
    ("change", "name", "account_type"),
    [
        (AccountUpdate(name="Rainy day"), "Rainy day", AccountType.CURRENT),
        (AccountUpdate(type=AccountType.SAVINGS), "Everyday", AccountType.SAVINGS),
        (AccountUpdate(), "Everyday", AccountType.CURRENT),
    ],
)
def test_update_keeps_a_value_that_the_change_does_not_have(
    account_service: AccountService, stored_ada: User, change: AccountUpdate, name: str, account_type: AccountType
) -> None:
    created = account_service.create(stored_ada, new_account())

    updated = account_service.update(stored_ada, created.id, change)

    assert (updated.name, updated.type) == (name, account_type)


def test_the_service_commits_the_change(session: Session, account_service: AccountService, stored_ada: User) -> None:
    created = account_service.create(stored_ada, new_account())

    account_service.update(stored_ada, created.id, AccountUpdate(name="Rainy day"))

    # A rollback removes only the changes after the last commit.
    session.rollback()
    assert session.exec(select(Account).where(Account.id == created.id)).one().name == "Rainy day"


@pytest.mark.parametrize("role", [AccountRole.WRITER, AccountRole.READER])
def test_update_refuses_a_member_who_is_not_an_owner(
    session: Session,
    account_service: AccountService,
    stored_ada: User,
    account: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account, stored_ada, role)

    with pytest.raises(AccountActionForbiddenError):
        account_service.update(stored_ada, account.id, AccountUpdate(name="Rainy day", type=AccountType.SAVINGS))

    session.expire_all()
    row = session.exec(select(Account).where(Account.id == account.id)).one()
    assert (row.name, row.type) == ("Everyday", AccountType.CURRENT)


def test_update_refuses_a_person_who_is_not_a_member(
    session: Session, account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    with pytest.raises(AccountNotFoundError):
        account_service.update(stored_grace, created.id, AccountUpdate(name="Of Grace"))

    session.expire_all()
    assert session.exec(select(Account).where(Account.id == created.id)).one().name == "Everyday"


def test_update_refuses_an_account_that_does_not_exist(account_service: AccountService, stored_ada: User) -> None:
    with pytest.raises(AccountNotFoundError):
        account_service.update(stored_ada, uuid.uuid4(), AccountUpdate(name="Rainy day"))


def test_delete_removes_the_account_and_its_member_rows(
    session: Session,
    account_service: AccountService,
    stored_ada: User,
    stored_grace: User,
    account: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account, stored_ada, AccountRole.OWNER)
    add_member(account, stored_grace, AccountRole.WRITER)
    account_id = account.id

    account_service.delete(stored_ada, account_id)

    session.expire_all()
    assert session.exec(select(Account).where(Account.id == account_id)).all() == []
    assert session.exec(select(AccountMember).where(AccountMember.account_id == account_id)).all() == []


def test_after_a_delete_no_member_has_the_account_in_the_list(
    account_service: AccountService,
    stored_ada: User,
    stored_grace: User,
    account: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account, stored_ada, AccountRole.OWNER)
    add_member(account, stored_grace, AccountRole.READER)
    of_grace = account_service.create(stored_grace, new_account("Of Grace"))

    account_service.delete(stored_ada, account.id)

    assert account_service.list_for_user(stored_ada) == []
    # The other account of the person stays.
    assert account_service.list_for_user(stored_grace) == [of_grace]


def test_after_a_delete_the_account_is_not_found(account_service: AccountService, stored_ada: User) -> None:
    created = account_service.create(stored_ada, new_account())

    account_service.delete(stored_ada, created.id)

    with pytest.raises(AccountNotFoundError):
        account_service.get(stored_ada, created.id)
    with pytest.raises(AccountNotFoundError):
        account_service.delete(stored_ada, created.id)


def test_the_service_commits_the_delete(session: Session, account_service: AccountService, stored_ada: User) -> None:
    created = account_service.create(stored_ada, new_account())

    account_service.delete(stored_ada, created.id)

    # A rollback removes only the changes after the last commit.
    session.rollback()
    assert session.exec(select(Account).where(Account.id == created.id)).all() == []


@pytest.mark.parametrize("role", [AccountRole.WRITER, AccountRole.READER])
def test_delete_refuses_a_member_who_is_not_an_owner(
    session: Session,
    account_service: AccountService,
    stored_ada: User,
    account: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account, stored_ada, role)

    with pytest.raises(AccountActionForbiddenError):
        account_service.delete(stored_ada, account.id)

    session.expire_all()
    assert session.exec(select(Account).where(Account.id == account.id)).one().name == "Everyday"
    assert account_service.get(stored_ada, account.id).role is role


def test_delete_refuses_a_person_who_is_not_a_member(
    account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    with pytest.raises(AccountNotFoundError):
        account_service.delete(stored_grace, created.id)

    assert account_service.get(stored_ada, created.id) == created


def test_delete_refuses_an_account_that_does_not_exist(account_service: AccountService, stored_ada: User) -> None:
    with pytest.raises(AccountNotFoundError):
        account_service.delete(stored_ada, uuid.uuid4())
