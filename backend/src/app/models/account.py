from enum import StrEnum

from sqlalchemy import CheckConstraint
from sqlmodel import AutoString, Field, SQLModel

from app.models.checks import one_of
from app.models.mixins import CreatedAtMixin, PrimaryKeyMixin


class AccountType(StrEnum):
    CASH = "cash"
    CURRENT = "current"
    SAVINGS = "savings"
    CREDIT_CARD = "credit_card"


class Account(SQLModel, PrimaryKeyMixin, CreatedAtMixin, table=True):
    """A place that holds money, in one currency.

    The table has no column for the balance. The app calculates a balance, and does not store it.
    """

    __table_args__ = (
        CheckConstraint(one_of("type", AccountType), name="type_valid"),
        # An ISO 4217 code, for example EUR. The rule checks the shape only, not that the code is in use.
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_format"),
    )

    name: str
    # The column is text with a check rule, not a Postgres enum type. An enum type is hard to change in
    # a later migration. A row from the database gives a plain `str`, which is equal to its enum member.
    type: AccountType = Field(sa_type=AutoString)
    currency: str
