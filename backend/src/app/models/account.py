import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints
from pydantic import Field as PydanticField
from pydantic_core import PydanticCustomError
from sqlalchemy import BigInteger, CheckConstraint, UniqueConstraint
from sqlmodel import AutoString, Field, SQLModel

from app.currencies import CURRENCY_DECIMALS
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

    The table has no column for the balance. The app calculates a balance from the opening balance
    and the transactions, and does not store it.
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
    # What the account held before its first transaction. A count of minor units, for example cents,
    # in the currency of the account. This is the one amount with a sign: it is a total, not a
    # transaction. A credit card with a debt starts below zero.
    # The database also has the default, so a row that an older version of the app writes gets zero.
    opening_balance: int = Field(default=0, sa_type=BigInteger, sa_column_kwargs={"server_default": "0"})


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


def _known_currency(code: str) -> str:
    """Give the code back when it is in the table of the currencies. Refuse each other text."""
    if code not in CURRENCY_DECIMALS:
        # The client gets this message, as it is.
        raise PydanticCustomError(
            "currency_unknown", "The currency must be an ISO 4217 code in capital letters, for example EUR."
        )
    return code


# The spaces at the two ends go first. Then the name must have 1 to 100 characters.
AccountName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
CurrencyCode = Annotated[str, AfterValidator(_known_currency)]
# A count of minor units, with a sign. It must fit in the column, which has 64 bits. Text and a number
# with a fraction are refused, and not changed to an integer.
OpeningBalance = Annotated[int, PydanticField(strict=True, ge=-(2**63), le=2**63 - 1)]


class AccountCreate(BaseModel):
    """What a client sends to make an account. Values that break a rule do not make this object."""

    name: AccountName
    type: AccountType
    currency: CurrencyCode
    # What the account held before its first transaction. Below zero for a debt.
    opening_balance: OpeningBalance = 0


class AccountUpdate(BaseModel):
    """What a client sends to change an account. A field with no value, or with null, stays as it is.

    The rules for the values are the same as for a new account.
    """

    # A field that is not in this list is refused, and not ignored. So a client that sends `currency`
    # learns that the currency did not change. The amounts of an account are in its currency, so a
    # change makes them wrong.
    model_config = ConfigDict(extra="forbid")

    name: AccountName | None = None
    type: AccountType | None = None
    opening_balance: OpeningBalance | None = None


class AccountPublic(BaseModel):
    """What a client learns about an account."""

    id: uuid.UUID
    name: str
    type: AccountType
    currency: str
    created_at: datetime
    # The role of the person who asks. Another member of the same account can see another role.
    role: AccountRole
    # The two amounts are counts of minor units, for example cents, in the currency of the account.
    # Each one can be below zero.
    opening_balance: int
    # The opening balance and each transaction of the account together. The app calculates it for
    # each answer, and does not store it.
    balance: int


# The spaces at the two ends go first. No email address is longer than 320 characters.
MemberEmail = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=320)]


class AccountMemberCreate(BaseModel):
    """What an owner sends to give a person access to an account.

    The email only finds the person, so it has no rule for its shape. An email that no user has finds nobody.
    """

    email: MemberEmail
    role: AccountRole


class AccountMemberUpdate(BaseModel):
    """What an owner sends to change a member of an account. Only the role can change."""

    # A field that is not in this list is refused, and not ignored, as for a change of an account.
    model_config = ConfigDict(extra="forbid")

    role: AccountRole


class AccountMemberPublic(BaseModel):
    """What a member of an account learns about a member of the same account."""

    user_id: uuid.UUID
    email: str
    # Google does not always send a name, so the name can be empty.
    name: str | None
    role: AccountRole
