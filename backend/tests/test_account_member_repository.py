import uuid
from collections.abc import Callable

from sqlmodel import Session

from app.models.account import Account, AccountMember, AccountRole
from app.models.user import User
from app.repositories.account_member import AccountMemberRepository


def test_the_repository_saves_and_finds_a_member(session: Session, account: Account, stored_ada: User) -> None:
    repository = AccountMemberRepository(session)

    member = repository.save(AccountMember(account_id=account.id, user_id=stored_ada.id, role=AccountRole.OWNER))

    # Remove the member from the memory of the session, so the next line reads the row of the database.
    session.expire_all()
    assert repository.get_by_id(member.id) == member


def test_get_by_account_and_user_gives_the_member(
    session: Session,
    account: Account,
    stored_ada: User,
    stored_grace: User,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account, stored_ada, AccountRole.OWNER)
    of_grace = add_member(account, stored_grace, AccountRole.READER)

    assert AccountMemberRepository(session).get_by_account_and_user(account.id, stored_grace.id) == of_grace


def test_get_by_account_and_user_gives_nothing_for_a_person_who_is_not_a_member(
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
    repository = AccountMemberRepository(session)

    # Each person is a member, but of a different account.
    assert repository.get_by_account_and_user(account.id, stored_grace.id) is None
    assert repository.get_by_account_and_user(savings.id, stored_ada.id) is None


def test_list_by_account_gives_each_member_with_the_user(
    session: Session,
    account: Account,
    stored_ada: User,
    stored_grace: User,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    of_ada = add_member(account, stored_ada, AccountRole.OWNER)
    of_grace = add_member(account, stored_grace, AccountRole.READER)

    members = AccountMemberRepository(session).list_by_account(account.id)

    assert members == [(of_ada, stored_ada), (of_grace, stored_grace)]


def test_list_by_account_does_not_give_the_members_of_another_account(
    session: Session,
    account: Account,
    stored_ada: User,
    stored_grace: User,
    add_account: Callable[[str], Account],
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    savings = add_account("Rainy day")
    add_member(account, stored_ada, AccountRole.OWNER)
    of_grace = add_member(savings, stored_grace, AccountRole.OWNER)

    assert AccountMemberRepository(session).list_by_account(savings.id) == [(of_grace, stored_grace)]


def test_list_by_account_gives_nothing_for_an_account_that_does_not_exist(session: Session, stored_ada: User) -> None:
    assert AccountMemberRepository(session).list_by_account(uuid.uuid4()) == []


def test_list_by_account_sorts_by_email_and_a_capital_letter_changes_nothing(
    session: Session,
    account: Account,
    google_issuer: str,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    repository = AccountMemberRepository(session)
    for subject, email in enumerate(["grace@example.com", "Charles@example.com", "ada@example.com"]):
        user = User(issuer=google_issuer, subject=str(subject), email=email)
        session.add(user)
        session.flush()
        add_member(account, user, AccountRole.READER)

    members = repository.list_by_account(account.id)

    # A sort that puts the capital letters first gives "Charles" before "ada".
    assert [user.email for _, user in members] == ["ada@example.com", "Charles@example.com", "grace@example.com"]
