import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, TransactionServiceDep
from app.models.transaction import (
    TransactionCreate,
    TransactionPage,
    TransactionPublic,
    TransactionQuery,
    TransactionUpdate,
)

# The docs do not learn these answers from the dependency that gives the user, so they are here.
# A transaction is a part of an account, so the path of each route starts with the account.
router = APIRouter(
    prefix="/accounts/{account_id}/transactions",
    tags=["transactions"],
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Nobody is signed in."},
        status.HTTP_403_FORBIDDEN: {"description": "The sign-in gave no verified email address."},
        status.HTTP_404_NOT_FOUND: {"description": "The person has no account with this ID."},
        status.HTTP_409_CONFLICT: {"description": "A different user has the email address of the sign-in."},
    },
)

# The list has the transactions of all the accounts of the person, so its path has no account.
list_router = APIRouter(
    prefix="/transactions",
    tags=["transactions"],
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Nobody is signed in."},
        status.HTTP_403_FORBIDDEN: {"description": "The sign-in gave no verified email address."},
        status.HTTP_409_CONFLICT: {"description": "A different user has the email address of the sign-in."},
    },
)

# The answer of a route that writes, when the person is a member with no right to write.
WRITE_RESPONSES: dict[int | str, dict[str, Any]] = {
    status.HTTP_403_FORBIDDEN: {
        "description": (
            "The sign-in gave no verified email address, or the role of the person in the account permits no write. "
            "For a transfer, the person needs the right to write in its two accounts."
        )
    },
}

# The answer of the route that records a transaction, when the person cannot see the counter account of a transfer.
COUNTER_NOT_FOUND_RESPONSE: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: {
        "description": (
            "The person has no account with this ID, or no account with the ID of the counter account of a transfer."
        )
    },
}

# The answer of a route for one transaction, when the account has no transaction with the ID of the path.
NOT_FOUND_RESPONSE: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: {
        "description": "The person has no account with this ID, or the account has no transaction with this ID."
    },
}


@router.post("", status_code=status.HTTP_201_CREATED, responses=WRITE_RESPONSES | COUNTER_NOT_FOUND_RESPONSE)
def create(
    user: CurrentUser,
    transaction_service: TransactionServiceDep,
    account_id: uuid.UUID,
    transaction_create: TransactionCreate,
) -> TransactionPublic:
    """Record an expense, an income or a transfer in an account. An owner and a writer can do this.

    `amount` is a count of minor units, for example cents, in the currency of the account. It is an
    integer that is more than zero, with no sign: `kind` gives the direction of the money. `date` is
    the day of the transaction, for example `2027-01-15`.

    `description` and `category_id` are optional. The category must be one of the categories of the
    signed-in person, and its kind must be the kind of the transaction.

    A transfer moves money from the account of the path to a second account of the person. It is one
    transaction, and not an expense and an income. `counter_account_id` is the account that receives
    the money, and it is necessary. The person needs the right to write in the two accounts. When the
    two accounts have different currencies, `counter_amount` is necessary: the amount that the counter
    account receives, in minor units of its own currency. The app does not convert money. When the two
    accounts have the same currency, `counter_amount` must be null or not there. A transfer has no
    category.

    The answer is 422 for a wrong value: an amount of zero, a negative amount, an amount with
    decimals, or a kind that is not `expense`, `income` or `transfer`. The answer is also 422 when the
    person has no category with the ID of the body, and when the category has a different kind.

    For a transfer, the answer is 422 when `counter_account_id` is not there, when it is the account of
    the path, when the body has a category, and when `counter_amount` breaks the rule of the
    currencies. The answer is also 422 when an expense or an income has `counter_account_id` or
    `counter_amount`.

    The answer is 404 when the account does not exist, and also when the person is not a member of it.
    The answer is 403 when the person is a reader of the account. The counter account of a transfer
    has the same two answers, with a message of its own.
    """
    return transaction_service.create(user, account_id, transaction_create)


@router.get("/{transaction_id}", responses=NOT_FOUND_RESPONSE)
def get(
    user: CurrentUser, transaction_service: TransactionServiceDep, account_id: uuid.UUID, transaction_id: uuid.UUID
) -> TransactionPublic:
    """Return one transaction of an account. Each member of the account can read it.

    `currency` is the currency of the account in `account_id`, and `amount` is in this currency.
    `category` has the name of the category and the name of its parent. Each member sees them, also
    when the category belongs to a different member. `created_by` is the ID of the user who recorded
    the transaction.

    A transfer is a transaction of its two accounts, so a member of only one of them reads it through
    that account. The answer is the same through each account: `account_id` is the account that the
    money leaves, and `counter_account_id` is the account that receives it. `counter_account_name` is
    null for a person who is not a member of the counter account. `counter_amount` is the amount that
    the counter account receives in its own currency. Only a transfer between two currencies has one.
    The three values are null for an expense and for an income.

    The answer is 404 when the account does not exist, and also when the person is not a member of it.
    The answer is 404, with a different message, when the account has no transaction with this ID.
    """
    return transaction_service.get(user, account_id, transaction_id)


@router.patch("/{transaction_id}", responses=WRITE_RESPONSES | NOT_FOUND_RESPONSE)
def update(
    user: CurrentUser,
    transaction_service: TransactionServiceDep,
    account_id: uuid.UUID,
    transaction_id: uuid.UUID,
    transaction_update: TransactionUpdate,
) -> TransactionPublic:
    """Change the amount, the date, the description or the category of a transaction.

    An owner and a writer can do this, also for a transaction that a different member recorded. A
    field that the body does not have stays as it is. Null removes the description or the category.
    The rules for the values are the same as for a new transaction, and the answer is 422 for a wrong value.

    The kind and the account cannot change, and the counter account of a transfer cannot change. The
    answer is 422 when the body has `kind`, `account_id`, `counter_account_id`, or a different field
    that is not one of the five.

    A new category must be one of the categories of the signed-in person, with the kind of the
    transaction. The category of a transaction that a different member recorded belongs to that
    member. The person can keep it, remove it with null, or set one of their own.

    The path of a transfer can have each of its two accounts. A change of a transfer needs the right
    to write in the two. `counter_amount` is the amount that the counter account receives, in minor
    units of its own currency. A transfer between two currencies always has one, so null is refused.
    A transfer in one currency never has one. A transfer has no category. An expense and an income
    have no counter amount. The answer is 422 for a value that the transaction cannot have. Null is
    accepted for a value that the transaction does not have.

    The answer is 404 when the account does not exist, and also when the person is not a member of it.
    The answer is 403 when the person is a reader of the account, and when the person cannot write in
    the second account of a transfer. The answer is 404, with a different message, when the account
    has no transaction with this ID.
    """
    return transaction_service.update(user, account_id, transaction_id, transaction_update)


@router.delete(
    "/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT, responses=WRITE_RESPONSES | NOT_FOUND_RESPONSE
)
def delete(
    user: CurrentUser, transaction_service: TransactionServiceDep, account_id: uuid.UUID, transaction_id: uuid.UUID
) -> None:
    """Remove a transaction from an account.

    An owner and a writer can do this, also for a transaction that a different member recorded.

    The path of a transfer can have each of its two accounts. The removal of a transfer needs the
    right to write in the two.

    The answer is 404 when the account does not exist, and also when the person is not a member of it.
    The answer is 403 when the person is a reader of the account, and when the person cannot write in
    the second account of a transfer. The answer is 404, with a different message, when the account
    has no transaction with this ID.
    """
    transaction_service.delete(user, account_id, transaction_id)


@list_router.get(
    "",
    responses={
        status.HTTP_404_NOT_FOUND: {"description": "The person has no account with the ID of the `account_id` filter."}
    },
)
def list_all(
    user: CurrentUser, transaction_service: TransactionServiceDep, query: Annotated[TransactionQuery, Query()]
) -> TransactionPage:
    """Return the transactions of the signed-in person, from the newest, in pages.

    The list has the transactions of each account where the person is a member. A transfer is in the
    list when the person is a member of its account or of its counter account, and it is there one
    time only. Each transaction is the same as the route of one transaction gives it.

    The newest `date` comes first. For one date, the transaction with the newest `created_at` comes first.

    Each filter is optional, and its description tells its rule. Two filters together give the
    transactions that match the two.

    A page has 50 transactions when `limit` is not there, and 200 at most. In the answer, `total` is
    the number of all the transactions that match the filters, in all the pages together.

    The answer is 404 when `account_id` is not an account of the person: the account does not exist,
    or the person is not a member of it. A `category_id` that no category has gives an empty list.

    The answer is 422 for a wrong value, for example a `limit` of more than 200, a date that is not a
    day in the ISO format, or an empty `q`. The answer is also 422 for a query value with a name that
    the route does not have. So a filter with a wrong name is not ignored.
    """
    return transaction_service.list_for_user(user, query)
