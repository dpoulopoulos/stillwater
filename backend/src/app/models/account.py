import uuid
from enum import StrEnum

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlmodel import AutoString, Field, SQLModel

from app.models.checks import one_of
from app.models.mixins import CreatedAtMixin, PrimaryKeyMixin


class AccountType(StrEnum):
    CASH = "cash"
    CURRENT = "current"
    SAVINGS = "savings"
    CREDIT_CARD = "credit_card"


class AccountRole(StrEnum):
    # Has every right.
    OWNER = "owner"
    # Can read and write.
    WRITER = "writer"
    # Can only read.
    READER = "reader"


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


class AccountMember(SQLModel, PrimaryKeyMixin, CreatedAtMixin, table=True):
    """A person who can use an account, and the role of that person.

    `created_at` is the time when the person got access.
    """

    __tablename__ = "account_member"
    __table_args__ = (
        # A person has one role for each account.
        UniqueConstraint("account_id", "user_id"),
        CheckConstraint(one_of("role", AccountRole), name="role_valid"),
    )

    # When the account goes, its member rows go too.
    account_id: uuid.UUID = Field(foreign_key="account.id", ondelete="CASCADE")
    # The column has no delete rule, so the database refuses to remove a user who is a member. The step
    # with the admin page decides what happens to the accounts of a deleted user.
    # The app lists the accounts of a person often, and the index makes that list fast.
    user_id: uuid.UUID = Field(foreign_key="user.id", index=True)
    # Text with a check rule, for the same reason as the type of an account.
    role: AccountRole = Field(sa_type=AutoString)
