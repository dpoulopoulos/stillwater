import uuid

from sqlmodel import Session

from app.models.account import Account, AccountRole, AccountType
from app.repositories.account import AccountRepository


class RemovedAccountRepository(AccountRepository):
    """A repository that acts as the database does when a parallel request deletes the second account of a transfer.

    For a new transfer: the first search of a counter account finds an account that is not in the
    database, with the person as its owner. The search finds the row, and then the other request
    deletes it. The account has the currency EUR.

    For a transfer that is there: the search of its second account finds nothing. The request has the
    row of the transfer, and then the database has no row for the account.
    """

    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.searches = 0

    def get_by_id_and_user(self, account_id: uuid.UUID, user_id: uuid.UUID) -> tuple[Account, AccountRole] | None:
        self.searches += 1
        if self.searches == 1:
            removed = Account(name="Removed", type=AccountType.SAVINGS, currency="EUR")
            removed.id = account_id
            return removed, AccountRole.OWNER
        return super().get_by_id_and_user(account_id, user_id)

    def get_by_id_with_role(
        self, account_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[Account, AccountRole | None] | None:
        return None
