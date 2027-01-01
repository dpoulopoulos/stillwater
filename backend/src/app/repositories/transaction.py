import uuid
from collections.abc import Collection
from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy import ColumnElement, and_, case, func, or_, union_all
from sqlalchemy.orm import aliased
from sqlmodel import Session, col, select
from sqlmodel.sql.expression import Select

from app.models.account import Account, AccountMember, AccountRole
from app.models.category import Category
from app.models.transaction import Transaction, TransactionKind, TransactionQuery
from app.repositories.base import BaseRepository


@dataclass(frozen=True)
class ListedTransaction:
    """A transaction of a list, with the rows of the other tables that an answer shows."""

    transaction: Transaction
    # The account in `account_id`. The amount of the transaction is in its currency.
    account: Account
    # The account that receives a transfer. `None` for an expense and for an income.
    counter_account: Account | None
    # The role of the person who asks in the counter account. `None` when the person is not a member of it.
    counter_role: AccountRole | None
    # `None` for a transaction with no category.
    category: Category | None
    # The name of the parent of the category. `None` for a top category.
    parent_name: str | None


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

    def list_for_user(
        self, user_id: uuid.UUID, roles: Collection[AccountRole], query: TransactionQuery
    ) -> tuple[list[ListedTransaction], int]:
        """Give one page of the transactions that the person can see, and the number of all that match.

        The person sees the transactions of each account where they are a member with one of the
        roles. A transfer is a transaction of its two accounts, so one of the two is sufficient. A
        transfer between two such accounts is in the list one time.

        The query has the filters and the page. The newest day comes first. For one day, the
        transaction that the app recorded last comes first.

        One query gives the page with the rows of the other tables, and one query counts. The number
        of the queries is the same for a long list of accounts and for a large page.
        """
        conditions = self._conditions_for_user(user_id, roles, query)
        total = self.session.exec(select(func.count()).select_from(Transaction).where(*conditions)).one()

        own = aliased(Account)
        counter = aliased(Account)
        counter_member = aliased(AccountMember)
        parent = aliased(Category)
        # `select` of SQLModel knows the types of four columns at most, so the types are here.
        columns: Select[Transaction, Account, Account | None, str | None, Category | None, str | None] = Select(
            Transaction, own, counter, col(counter_member.role), Category, col(parent.name)
        )
        statement = (
            columns.join(own, col(own.id) == col(Transaction.account_id))
            # An outer join keeps the transaction when it has no row in the other table.
            .outerjoin(counter, col(counter.id) == col(Transaction.counter_account_id))
            # A person has one member row for each account at most, so this makes no second row for a transfer.
            .outerjoin(
                counter_member,
                and_(
                    col(counter_member.account_id) == col(Transaction.counter_account_id),
                    col(counter_member.user_id) == user_id,
                ),
            )
            .outerjoin(Category, col(Category.id) == col(Transaction.category_id))
            .outerjoin(parent, col(parent.id) == col(Category.parent_id))
            .where(*conditions)
            # Two transactions can have the same day and the same time of recording. The ID keeps their
            # order the same each time, so no transaction is in two pages.
            .order_by(col(Transaction.date).desc(), col(Transaction.created_at).desc(), col(Transaction.id).desc())
            .limit(query.limit)
            .offset(query.offset)
        )
        listed = [
            ListedTransaction(
                transaction=transaction,
                account=account,
                counter_account=counter_account,
                # The database gives the role as plain text.
                counter_role=None if role is None else AccountRole(role),
                category=category,
                parent_name=parent_name,
            )
            for transaction, account, counter_account, role, category, parent_name in self.session.exec(statement).all()
        ]
        return listed, total

    @staticmethod
    def _conditions_for_user(
        user_id: uuid.UUID, roles: Collection[AccountRole], query: TransactionQuery
    ) -> list[ColumnElement[bool]]:
        """Give the conditions of the list of a person: what the person can see, and each filter of the query.

        The conditions use no join. So the query that counts and the query that gives the page can
        use the same ones.
        """
        # The accounts where the person is a member with one of the roles.
        visible = select(AccountMember.account_id).where(
            AccountMember.user_id == user_id, col(AccountMember.role).in_(roles)
        )
        conditions: list[ColumnElement[bool]] = [
            or_(col(Transaction.account_id).in_(visible), col(Transaction.counter_account_id).in_(visible))
        ]
        if query.account_id is not None:
            conditions.append(
                or_(
                    col(Transaction.account_id) == query.account_id,
                    col(Transaction.counter_account_id) == query.account_id,
                )
            )
        if query.kind is not None:
            conditions.append(col(Transaction.kind) == query.kind)
        if query.category_id is not None:
            # The category, and its children when it is a top category.
            in_the_filter = select(Category.id).where(
                or_(col(Category.id) == query.category_id, col(Category.parent_id) == query.category_id)
            )
            conditions.append(col(Transaction.category_id).in_(in_the_filter))
        if query.date_from is not None:
            conditions.append(col(Transaction.date) >= query.date_from)
        if query.date_to is not None:
            conditions.append(col(Transaction.date) <= query.date_to)
        if query.min_amount is not None:
            conditions.append(col(Transaction.amount) >= query.min_amount)
        if query.max_amount is not None:
            conditions.append(col(Transaction.amount) <= query.max_amount)
        if query.q is not None:
            # `autoescape` makes `%` and `_` of the text plain characters, and not signs of a pattern.
            conditions.append(col(Transaction.description).icontains(query.q, autoescape=True))
        return conditions
