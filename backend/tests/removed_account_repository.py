import uuid

from app.models.account import Account, AccountRole
from app.repositories.account import AccountRepository


class RemovedAccountRepository(AccountRepository):
    """A repository that does not find the second account of a transfer.

    It acts as the database does when a parallel request deletes an account after the read of a
    transfer: the request has the row of the transfer, and then the database has no row for the account.
    """

    def get_by_id_with_role(
        self, account_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[Account, AccountRole | None] | None:
        return None
