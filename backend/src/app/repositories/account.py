import uuid

from sqlalchemy import and_, func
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

    def get_by_id_with_role(
        self, account_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[Account, AccountRole | None] | None:
        """Give the account with the role of the person. The role is `None` when the person is not a member of it.

        The answer is `None` only when there is no account with this ID. So the caller learns that an
        account exists, also when the person cannot see it. Use it only for an account that the app
        already connects to the person, for example the second account of a transfer. For an account
        that a client gives, use `get_by_id_and_user`.
        """
        statement = (
            select(Account, AccountMember.role)
            # An outer join keeps the account when the person has no member row.
            .outerjoin(
                AccountMember,
                and_(col(AccountMember.account_id) == col(Account.id), col(AccountMember.user_id) == user_id),
            )
            .where(Account.id == account_id)
        )
        found = self.session.exec(statement).first()
        if found is None:
            return None
        account, role = found
        # The database gives the role as plain text.
        return account, None if role is None else AccountRole(role)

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
