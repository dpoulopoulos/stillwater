import datetime
import uuid
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, StringConstraints, ValidationInfo, field_validator
from pydantic import Field as BodyField
from pydantic_core import PydanticCustomError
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


# The largest amount that the column of the database holds: a 64-bit integer.
MAX_AMOUNT = 2**63 - 1


def _no_number_as_a_date(value: object) -> object:
    """Refuse a number as a date. Give each other value back, and Pydantic checks it.

    Without this, Pydantic reads a number as the seconds from 1970, and 0 becomes a date.
    """
    if isinstance(value, int | float):
        # The client gets this message, as it is.
        raise PydanticCustomError("date_type", "Input should be a valid date in the format YYYY-MM-DD")
    return value


def _without_null(schema: dict[str, Any]) -> None:
    """Take null from the schema of a field. Use it for a field that refuses null from a client."""
    schema["anyOf"] = [option for option in schema["anyOf"] if option != {"type": "null"}]
    del schema["default"]


# The money of these kinds arrives in one account or leaves one account. They have no counter account.
_KINDS_WITH_ONE_ACCOUNT = (TransactionKind.EXPENSE, TransactionKind.INCOME)

# A count of minor units, for example cents, with no sign. `strict` refuses a number with decimals,
# also 12.0, and a number in a text. Without it, Pydantic changes them to an integer.
Amount = Annotated[int, BodyField(strict=True, gt=0, le=MAX_AMOUNT)]
# A day as a text in the ISO format, for example 2027-01-15.
TransactionDate = Annotated[datetime.date, BeforeValidator(_no_number_as_a_date)]
# The spaces at the two ends go first. Then the description must have 1 to 200 characters.
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class TransactionCreate(BaseModel):
    """What a client sends to record an expense, an income or a transfer.

    Values that break a rule do not make this object. Each kind has its own values: only an expense
    and an income can have a category, and only a transfer has a counter account and can have a
    counter amount. Null is accepted for a value that the kind does not have.

    These values do not know the two accounts of a transfer. So the service checks the counter account
    and the currencies.
    """

    # The checks of the fields below read the kind, so the kind is the first field.
    kind: TransactionKind
    # For a transfer: the amount that leaves the account of the path, in the currency of that account.
    amount: Amount
    date: TransactionDate
    # A transaction with no description has null here, and not an empty text.
    description: Description | None = None
    # A category of the person who records the transaction, with the kind of the transaction.
    category_id: uuid.UUID | None = None
    # The account that receives a transfer. A transfer always has one, so the check also runs when the
    # field is not there.
    counter_account_id: uuid.UUID | None = BodyField(default=None, validate_default=True)
    # The amount that the counter account receives, in its own currency. Only for a transfer between
    # two currencies.
    counter_amount: Amount | None = None

    @field_validator("category_id")
    @classmethod
    def _no_category_for_a_transfer(cls, value: uuid.UUID | None, info: ValidationInfo) -> uuid.UUID | None:
        """Refuse a category for a transfer. A transfer is not spending and not earning."""
        if info.data.get("kind") == TransactionKind.TRANSFER and value is not None:
            # The client gets this message, as it is.
            raise PydanticCustomError("transfer_category", "A transfer has no category.")
        return value

    @field_validator("counter_account_id")
    @classmethod
    def _counter_account_for_a_transfer_only(cls, value: uuid.UUID | None, info: ValidationInfo) -> uuid.UUID | None:
        """Refuse a transfer with no counter account, and a counter account for a different kind."""
        # With a wrong kind, the values have no kind. Then the client gets only the problem of the kind.
        kind = info.data.get("kind")
        if kind == TransactionKind.TRANSFER and value is None:
            # The client gets these messages, as they are.
            raise PydanticCustomError("counter_account_required", "A transfer needs a counter account.")
        if kind in _KINDS_WITH_ONE_ACCOUNT and value is not None:
            raise PydanticCustomError("counter_account_not_allowed", "Only a transfer has a counter account.")
        return value

    @field_validator("counter_amount")
    @classmethod
    def _counter_amount_for_a_transfer_only(cls, value: int | None, info: ValidationInfo) -> int | None:
        """Refuse a counter amount for an expense and for an income. They have one account only."""
        if info.data.get("kind") in _KINDS_WITH_ONE_ACCOUNT and value is not None:
            # The client gets this message, as it is.
            raise PydanticCustomError("counter_amount_not_allowed", "Only a transfer has a counter amount.")
        return value


class TransactionUpdate(BaseModel):
    """What a client sends to change a transaction. A field that the client does not send stays as it is.

    Null removes the description, the category or the counter amount. The rules for the values are the
    same as for a new transaction.
    """

    # Null is different from a field that is not there. So the service must read only the fields that
    # the client gave: `model_dump(exclude_unset=True)`.

    # A field that is not in this list is refused, and not ignored, as for a change of an account.
    # So a client that sends `kind` or `account_id` learns that the value did not change.
    model_config = ConfigDict(extra="forbid")

    # A transaction always has an amount and a date. `None` is only the default, which tells that the
    # client gave no value. The check below refuses null from a client, and the schema does not show it.
    amount: Amount | None = BodyField(default=None, json_schema_extra=_without_null)
    date: TransactionDate | None = BodyField(default=None, json_schema_extra=_without_null)
    description: Description | None = None
    category_id: uuid.UUID | None = None
    # The amount that the counter account of a transfer receives, in its own currency. These values do
    # not know the kind of the transaction and the currencies of the accounts. So the service checks
    # that the transaction can have the value.
    counter_amount: Amount | None = None

    @field_validator("amount", "date")
    @classmethod
    def _refuse_null(cls, value: object) -> object:
        """Refuse null for a field that a transaction always has. Pydantic does not check a default."""
        if value is None:
            # The client gets this message, as it is.
            raise PydanticCustomError(
                "value_required", "A transaction always has this value. To keep the value, do not send the field."
            )
        return value


class TransactionCategoryPublic(BaseModel):
    """What a member of an account learns about the category of a transaction.

    The category can belong to a different member, so this has no more than the two names.
    """

    id: uuid.UUID
    name: str
    # Empty for a top category.
    parent_name: str | None


class TransactionPublic(BaseModel):
    """What a client learns about one transaction.

    A transfer is the same from each of its two accounts: `account_id` is always the account that the
    money leaves, and `counter_account_id` is always the account that receives it.
    """

    id: uuid.UUID
    account_id: uuid.UUID
    kind: TransactionKind
    # A count of minor units with no sign. The kind gives the direction of the money. The money of a
    # transfer leaves the account in `account_id`.
    amount: int
    # The currency of the account in `account_id`. The amount is in this currency.
    currency: str
    date: datetime.date
    description: str | None
    # Empty for a transaction with no category.
    category: TransactionCategoryPublic | None
    # The account that receives a transfer. Empty for an expense and for an income.
    counter_account_id: uuid.UUID | None
    # Empty also for a person who is not a member of the counter account.
    counter_account_name: str | None
    # The amount that the counter account receives, in its own currency. Only a transfer between two
    # currencies has one. With no counter amount, the counter account receives the amount.
    counter_amount: int | None
    # The ID of the user who recorded the transaction.
    created_by: uuid.UUID
    created_at: datetime.datetime
