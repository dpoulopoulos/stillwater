import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.exceptions import (
    AccountActionForbiddenError,
    AccountNotFoundError,
    MemberEmailNotFoundError,
    MemberExistsError,
)
from app.models.account import (
    Account,
    AccountCreate,
    AccountMember,
    AccountMemberCreate,
    AccountMemberPublic,
    AccountRole,
    AccountType,
    AccountUpdate,
)
from app.models.user import User
from app.rights import AccountAction
from app.services import account as account_service_module
from app.services.account import AccountService


def new_account(name: str = "Everyday") -> AccountCreate:
    """Give the values of a new account, as a client sends them."""
    return AccountCreate(name=name, type=AccountType.CURRENT, currency="EUR")


def new_member(email: str = "grace@example.com", role: AccountRole = AccountRole.READER) -> AccountMemberCreate:
    """Give the values of a new member, as an owner sends them."""
    return AccountMemberCreate(email=email, role=role)


def members_of(session: Session, account_id: uuid.UUID) -> list[tuple[uuid.UUID, str]]:
    """Give the user and the role of each member row of the account, as the database has it."""
    session.expire_all()
    rows = session.exec(select(AccountMember).where(AccountMember.account_id == account_id)).all()
    return sorted((row.user_id, row.role) for row in rows)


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
    with pytest.raises(AccountActionForbiddenError):
        account_service.list_members(stored_ada, created.id)
    with pytest.raises(AccountActionForbiddenError):
        account_service.add_member(stored_ada, created.id, new_member())

    assert asked == [
        (AccountRole.OWNER, AccountAction.READ),
        (AccountRole.OWNER, AccountAction.CHANGE_ACCOUNT),
        (AccountRole.OWNER, AccountAction.DELETE_ACCOUNT),
        (AccountRole.OWNER, AccountAction.READ),
        (AccountRole.OWNER, AccountAction.MANAGE_MEMBERS),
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


def test_list_members_gives_each_member_in_the_order_of_the_emails(
    account_service: AccountService,
    stored_ada: User,
    stored_grace: User,
    account: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account, stored_grace, AccountRole.OWNER)
    add_member(account, stored_ada, AccountRole.WRITER)

    members = account_service.list_members(stored_grace, account.id)

    assert members == [
        AccountMemberPublic(
            user_id=stored_ada.id, email="ada@example.com", name="Ada Lovelace", role=AccountRole.WRITER
        ),
        AccountMemberPublic(
            user_id=stored_grace.id, email="grace@example.com", name="Grace Hopper", role=AccountRole.OWNER
        ),
    ]


@pytest.mark.parametrize("role", AccountRole)
def test_list_members_gives_the_list_to_a_member_with_each_role(
    account_service: AccountService,
    stored_ada: User,
    stored_grace: User,
    account: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account, stored_ada, AccountRole.OWNER)
    add_member(account, stored_grace, role)

    members = account_service.list_members(stored_grace, account.id)

    assert [(member.user_id, member.role) for member in members] == [
        (stored_ada.id, AccountRole.OWNER),
        (stored_grace.id, role),
    ]


def test_list_members_gives_a_member_with_no_name(
    account_service: AccountService, removed_user: User, session: Session
) -> None:
    # Google gave no name for this person.
    session.add(removed_user)
    session.flush()
    created = account_service.create(removed_user, new_account())

    [member] = account_service.list_members(removed_user, created.id)

    assert (member.email, member.name) == ("nobody@example.com", None)


def test_list_members_does_not_give_the_members_of_another_account(
    account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    of_ada = account_service.create(stored_ada, new_account("Of Ada"))
    account_service.create(stored_grace, new_account("Of Grace"))

    assert [member.user_id for member in account_service.list_members(stored_ada, of_ada.id)] == [stored_ada.id]


def test_list_members_refuses_a_person_who_is_not_a_member(
    account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    with pytest.raises(AccountNotFoundError):
        account_service.list_members(stored_grace, created.id)


def test_list_members_refuses_an_account_that_does_not_exist(account_service: AccountService, stored_ada: User) -> None:
    with pytest.raises(AccountNotFoundError):
        account_service.list_members(stored_ada, uuid.uuid4())


@pytest.mark.parametrize("role", AccountRole)
def test_add_member_gives_the_person_access_with_the_role(
    session: Session, account_service: AccountService, stored_ada: User, stored_grace: User, role: AccountRole
) -> None:
    created = account_service.create(stored_ada, new_account())

    account_service.add_member(stored_ada, created.id, new_member(role=role))

    assert members_of(session, created.id) == sorted([(stored_ada.id, "owner"), (stored_grace.id, role.value)])


def test_add_member_gives_the_member_as_the_client_sees_it(
    account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    member = account_service.add_member(stored_ada, created.id, new_member(role=AccountRole.WRITER))

    assert member == AccountMemberPublic(
        user_id=stored_grace.id, email="grace@example.com", name="Grace Hopper", role=AccountRole.WRITER
    )
    assert member in account_service.list_members(stored_ada, created.id)


def test_after_add_member_the_list_of_the_person_shows_the_account_with_the_role(
    account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    created = account_service.create(stored_ada, new_account())
    assert account_service.list_for_user(stored_grace) == []

    account_service.add_member(stored_ada, created.id, new_member(role=AccountRole.READER))

    # The access starts at once. The person does not accept an invitation.
    assert account_service.list_for_user(stored_grace) == [created.model_copy(update={"role": AccountRole.READER})]
    assert account_service.get(stored_grace, created.id).role is AccountRole.READER


@pytest.mark.parametrize("email", ["GRACE@EXAMPLE.COM", "Grace@Example.com", "grace@example.com"])
def test_add_member_ignores_the_case_of_the_letters_of_the_email(
    session: Session, account_service: AccountService, stored_ada: User, stored_grace: User, email: str
) -> None:
    created = account_service.create(stored_ada, new_account())

    member = account_service.add_member(stored_ada, created.id, new_member(email))

    # The answer has the email as the database has it.
    assert (member.user_id, member.email) == (stored_grace.id, "grace@example.com")


def test_the_service_commits_the_new_member(
    session: Session, account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    account_service.add_member(stored_ada, created.id, new_member())

    # A rollback removes only the changes after the last commit.
    session.rollback()
    assert (stored_grace.id, "reader") in members_of(session, created.id)


@pytest.mark.parametrize("role", [AccountRole.WRITER, AccountRole.READER])
def test_add_member_refuses_a_member_who_is_not_an_owner(
    session: Session,
    account_service: AccountService,
    stored_ada: User,
    stored_grace: User,
    account: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account, stored_ada, role)

    with pytest.raises(AccountActionForbiddenError):
        account_service.add_member(stored_ada, account.id, new_member())

    assert members_of(session, account.id) == [(stored_ada.id, role.value)]


@pytest.mark.parametrize("role", [AccountRole.WRITER, AccountRole.READER])
def test_a_member_who_is_not_an_owner_cannot_learn_if_an_email_has_signed_in(
    account_service: AccountService,
    stored_ada: User,
    stored_grace: User,
    account: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account, stored_ada, role)

    with pytest.raises(AccountActionForbiddenError) as with_a_user:
        account_service.add_member(stored_ada, account.id, new_member("grace@example.com"))
    with pytest.raises(AccountActionForbiddenError) as with_no_user:
        account_service.add_member(stored_ada, account.id, new_member("nobody@example.com"))

    assert with_a_user.value.message == with_no_user.value.message


def test_add_member_refuses_a_person_who_is_not_a_member(
    session: Session, account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    # A stranger cannot add themselves, and learns nothing about an email.
    with pytest.raises(AccountNotFoundError):
        account_service.add_member(stored_grace, created.id, new_member("grace@example.com", AccountRole.OWNER))
    with pytest.raises(AccountNotFoundError):
        account_service.add_member(stored_grace, created.id, new_member("nobody@example.com"))

    assert members_of(session, created.id) == [(stored_ada.id, "owner")]


def test_add_member_refuses_an_account_that_does_not_exist(
    account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    with pytest.raises(AccountNotFoundError):
        account_service.add_member(stored_ada, uuid.uuid4(), new_member())


def test_add_member_refuses_an_email_that_no_user_has(
    session: Session, account_service: AccountService, stored_ada: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    with pytest.raises(MemberEmailNotFoundError):
        account_service.add_member(stored_ada, created.id, new_member("nobody@example.com"))

    assert members_of(session, created.id) == [(stored_ada.id, "owner")]


def test_add_member_refuses_a_person_who_is_already_a_member(
    session: Session, account_service: AccountService, stored_ada: User, stored_grace: User
) -> None:
    created = account_service.create(stored_ada, new_account())
    account_service.add_member(stored_ada, created.id, new_member(role=AccountRole.READER))

    with pytest.raises(MemberExistsError):
        account_service.add_member(stored_ada, created.id, new_member("Grace@Example.com", AccountRole.OWNER))

    # The second add does not change the role.
    assert members_of(session, created.id) == sorted([(stored_ada.id, "owner"), (stored_grace.id, "reader")])


def test_an_owner_cannot_add_themselves_again(
    session: Session, account_service: AccountService, stored_ada: User
) -> None:
    created = account_service.create(stored_ada, new_account())

    with pytest.raises(MemberExistsError):
        account_service.add_member(stored_ada, created.id, new_member("ada@example.com", AccountRole.READER))

    assert members_of(session, created.id) == [(stored_ada.id, "owner")]


def test_the_second_of_two_parallel_adds_of_one_person_is_refused(
    session: Session,
    account_service: AccountService,
    late_account_service: AccountService,
    stored_ada: User,
    stored_grace: User,
) -> None:
    created = account_service.create(stored_ada, new_account())
    account_service.add_member(stored_ada, created.id, new_member(role=AccountRole.WRITER))

    # The search of this service finds no member, as the search of a parallel request does.
    with pytest.raises(MemberExistsError):
        late_account_service.add_member(stored_ada, created.id, new_member(role=AccountRole.READER))

    assert members_of(session, created.id) == sorted([(stored_ada.id, "owner"), (stored_grace.id, "writer")])
    # The session is not broken, so the service works after the refusal.
    assert len(account_service.list_members(stored_ada, created.id)) == 2
