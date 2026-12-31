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
