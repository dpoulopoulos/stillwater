import uuid
from collections.abc import Collection

import sqlalchemy as sa
from sqlalchemy import case, func, or_, union_all
from sqlmodel import Session, col, select

from app.models.transaction import Transaction, TransactionKind
from app.repositories.base import BaseRepository


class TransactionRepository(BaseRepository[Transaction]):
    """The queries on the transaction table."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Transaction)

    def net_change_by_account(self, account_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, int]:
        """Give, for each of the accounts, the sum of what its transactions add and take away.

        An income adds its amount. An expense takes its amount away, and so does a transfer that leaves
        the account. A transfer that arrives adds its counter amount, or its amount when it has no
        counter amount. Each sum is in the minor units of the currency of its account.

        The answer has each of the IDs. An account with no transactions has zero. All the sums come
        from one query, also for a long list of accounts.
        """
        changes = dict.fromkeys(account_ids, 0)
        if not changes:
            return changes
        # The rows where the account is the first one: money arrives only with an income.
        own: sa.Select[uuid.UUID, int] = sa.select(
            col(Transaction.account_id).label("account_id"),
            case(
                (col(Transaction.kind) == TransactionKind.INCOME, col(Transaction.amount)),
                else_=-col(Transaction.amount),
            ).label("change"),
        ).where(col(Transaction.account_id).in_(changes))
        # The rows where the account is the counter account: the transfers that it receives.
        received: sa.Select[uuid.UUID | None, int] = sa.select(
            col(Transaction.counter_account_id).label("account_id"),
            func.coalesce(col(Transaction.counter_amount), col(Transaction.amount)).label("change"),
        ).where(col(Transaction.counter_account_id).in_(changes))
        movements = union_all(own, received).subquery()
        statement = select(movements.c.account_id, func.sum(movements.c.change)).group_by(movements.c.account_id)
        for account_id, change in self.session.exec(statement).all():
            # Postgres gives the sum of 64-bit integers as a decimal number.
            changes[account_id] = int(change)
        return changes

    def get_by_id_and_account(self, transaction_id: uuid.UUID, account_id: uuid.UUID) -> Transaction | None:
        """Give the transaction with this ID, or `None` when the account has no transaction with this ID.

        The answer is also `None` for the transaction of a different account. A transfer is a
        transaction of its two accounts: the account that the money leaves, and the counter account.
        """
        statement = select(Transaction).where(
            Transaction.id == transaction_id,
            or_(col(Transaction.account_id) == account_id, col(Transaction.counter_account_id) == account_id),
        )
        return self.session.exec(statement).first()
