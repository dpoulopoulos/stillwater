import datetime
import uuid
from enum import StrEnum

from sqlalchemy import BigInteger, CheckConstraint, Index
from sqlmodel import AutoString, Field, SQLModel

from app.models.checks import one_of
from app.models.mixins import CreatedAtMixin, PrimaryKeyMixin


class TransactionKind(StrEnum):
    # Money leaves the account.
    EXPENSE = "expense"
    # Money arrives in the account.
    INCOME = "income"
    # Money goes from the account to the counter account.
    TRANSFER = "transfer"


class Transaction(SQLModel, PrimaryKeyMixin, CreatedAtMixin, table=True):
    """One movement of money: an expense, an income or a transfer.

    A transfer is one row. For the account in `account_id`, money leaves. For the account in
    `counter_account_id`, money arrives.
    """

    __table_args__ = (
        CheckConstraint(one_of("kind", TransactionKind), name="kind_valid"),
        # An amount has no sign. The kind gives the direction of the money.
        CheckConstraint("amount > 0", name="amount_positive"),
        # A check rule permits an empty column, so this rule is only for a transfer with a counter amount.
        CheckConstraint("counter_amount > 0", name="counter_amount_positive"),
        CheckConstraint("char_length(description) <= 200", name="description_length"),
        # A transfer is not spending and not earning, so it has no category.
        CheckConstraint(
            "kind <> 'transfer' OR (counter_account_id IS NOT NULL AND category_id IS NULL)", name="transfer_shape"
        ),
        # An expense and an income have one account only.
        CheckConstraint(
            "kind = 'transfer' OR (counter_account_id IS NULL AND counter_amount IS NULL)",
            name="counter_only_for_transfer",
        ),
        CheckConstraint("counter_account_id <> account_id", name="counter_account_different"),
        # The app lists the transactions of an account by date. The index also finds the rows of an
        # account when the account goes. The naming rules make the name.
        Index(None, "account_id", "date"),
    )

    # When the account goes, its transactions go too.
    account_id: uuid.UUID = Field(foreign_key="account.id", ondelete="CASCADE")
    # Text with a check rule, for the same reason as the type of an account.
    kind: TransactionKind = Field(sa_type=AutoString)
    # A count of minor units, for example cents, in the currency of the account. Always more than zero.
    # The largest 32-bit integer is too small for a currency with a low value, so the column has 64 bits.
    amount: int = Field(sa_type=BigInteger)
    # The day of the transaction. A date, not a time.
    date: datetime.date
    description: str | None = None
    # When the category goes, the transaction stays and has no category.
    category_id: uuid.UUID | None = Field(default=None, foreign_key="category.id", ondelete="SET NULL")
    # The account that receives a transfer. Empty for an expense and for an income.
    # When the counter account goes, the transfer goes too. This changes the balance of the account in
    # `account_id`: the money that left it with the transfer is there again.
    # The index finds the transfers that an account receives.
    counter_account_id: uuid.UUID | None = Field(default=None, foreign_key="account.id", ondelete="CASCADE", index=True)
    # The amount that the counter account receives, in its own currency. Only for a transfer between
    # two currencies. The database cannot compare the currencies of two accounts in a check rule, so
    # the service checks that the value is there only when the currencies are different.
    counter_amount: int | None = Field(default=None, sa_type=BigInteger)
    # The user who recorded the transaction. The column has no delete rule, as the user of an account
    # member. The step with the admin page decides what happens to the data of a deleted user.
    created_by: uuid.UUID = Field(foreign_key="user.id")
