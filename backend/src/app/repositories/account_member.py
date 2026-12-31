import uuid

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.models.account import AccountMember
from app.models.user import User
from app.repositories.base import BaseRepository


class AccountMemberRepository(BaseRepository[AccountMember]):
    """The queries on the account member table."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, AccountMember)

    def get_by_account_and_user(self, account_id: uuid.UUID, user_id: uuid.UUID) -> AccountMember | None:
        """Give the member row of the person in the account, or `None` when the person is not a member of it."""
        statement = select(AccountMember).where(
            AccountMember.account_id == account_id, AccountMember.user_id == user_id
        )
        return self.session.exec(statement).first()

    def list_by_account(self, account_id: uuid.UUID) -> list[tuple[AccountMember, User]]:
        """Give each member of the account, with the user of the member. Sort them by email."""
        statement = (
            select(AccountMember, User)
            .join(User, col(User.id) == col(AccountMember.user_id))
            .where(AccountMember.account_id == account_id)
            # Without `lower`, the place of a capital letter depends on the settings of the database.
            # No two users have the same email in lowercase, so the order is the same each time.
            .order_by(func.lower(User.email))
        )
        return [(member, user) for member, user in self.session.exec(statement).all()]

    def list_by_account_for_update(self, account_id: uuid.UUID) -> list[AccountMember]:
        """Give each member row of the account, and lock the rows until the transaction ends.

        A second request that asks for the same rows waits. Then it gets the rows as the first request
        left them. Use it before a change that depends on more than one member, for example on the
        number of the owners.
        """
        statement = (
            select(AccountMember)
            .where(AccountMember.account_id == account_id)
            # Each request locks the rows in the same order, so two requests cannot wait for each other.
            .order_by(col(AccountMember.id))
            .with_for_update()
            # Without this, a row that the session already has keeps its old values.
            .execution_options(populate_existing=True)
        )
        return list(self.session.exec(statement).all())
