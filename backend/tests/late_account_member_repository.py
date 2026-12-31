import uuid

from sqlmodel import Session

from app.models.account import AccountMember
from app.repositories.account_member import AccountMemberRepository


class LateAccountMemberRepository(AccountMemberRepository):
    """A repository that does not find the member at the first search.

    It acts as the database does for the second of two parallel requests that add the same person:
    the search finds no row, and then the other request saves its row.
    """

    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.searches = 0

    def get_by_account_and_user(self, account_id: uuid.UUID, user_id: uuid.UUID) -> AccountMember | None:
        self.searches += 1
        if self.searches == 1:
            return None
        return super().get_by_account_and_user(account_id, user_id)
