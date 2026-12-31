import uuid

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.models.account import Account, AccountMember, AccountRole
from app.repositories.base import BaseRepository


class AccountRepository(BaseRepository[Account]):
    """The queries on the account table."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Account)

    def get_by_id_and_user(self, account_id: uuid.UUID, user_id: uuid.UUID) -> tuple[Account, AccountRole] | None:
        """Give the account with the role of the person, or `None` when the person is not a member of it.

        The answer is also `None` when there is no account with this ID.
        """
        statement = (
            select(Account, AccountMember.role)
            .join(AccountMember, col(AccountMember.account_id) == col(Account.id))
            .where(Account.id == account_id, AccountMember.user_id == user_id)
        )
        found = self.session.exec(statement).first()
        if found is None:
            return None
        account, role = found
        # The database gives the role as plain text.
        return account, AccountRole(role)

    def list_by_user(self, user_id: uuid.UUID) -> list[tuple[Account, AccountRole]]:
        """Give each account where the person is a member, with the role of the person. Sort them by name."""
        statement = (
            select(Account, AccountMember.role)
            .join(AccountMember, col(AccountMember.account_id) == col(Account.id))
            .where(AccountMember.user_id == user_id)
            # Without `lower`, the place of a capital letter depends on the settings of the database.
            # Two accounts can have the same name, and the ID keeps their order the same each time.
            .order_by(func.lower(Account.name), col(Account.id))
        )
        # The database gives the role as plain text.
        return [(account, AccountRole(role)) for account, role in self.session.exec(statement).all()]
