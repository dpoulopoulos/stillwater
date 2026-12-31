from sqlmodel import Session

from app.models.account import AccountMember
from app.repositories.base import BaseRepository


class AccountMemberRepository(BaseRepository[AccountMember]):
    """The queries on the account member table."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, AccountMember)
