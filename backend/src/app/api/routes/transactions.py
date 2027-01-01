import uuid
from typing import Any

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, TransactionServiceDep
from app.models.transaction import TransactionCreate, TransactionPublic, TransactionUpdate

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

# The answer of a route that writes, when the person is a member with no right to write.
WRITE_RESPONSES: dict[int | str, dict[str, Any]] = {
    status.HTTP_403_FORBIDDEN: {
        "description": (
            "The sign-in gave no verified email address, or the role of the person in the account permits no write. "
            "For a transfer, the person needs the right to write in its two accounts."
        )
    },
}

# The answer of a route for one transaction, when the account has no transaction with the ID of the path.
NOT_FOUND_RESPONSE: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: {
        "description": "The person has no account with this ID, or the account has no transaction with this ID."
    },
}


@router.post("", status_code=status.HTTP_201_CREATED, responses=WRITE_RESPONSES)
def create(
    user: CurrentUser,
    transaction_service: TransactionServiceDep,
    account_id: uuid.UUID,
    transaction_create: TransactionCreate,
) -> TransactionPublic:
    """Record an expense or an income in an account. An owner and a writer can do this.

    `amount` is a count of minor units, for example cents, in the currency of the account. It is an
    integer that is more than zero, with no sign: `kind` gives the direction of the money. `date` is
    the day of the transaction, for example `2027-01-15`.

    `description` and `category_id` are optional. The category must be one of the categories of the
    signed-in person, and its kind must be the kind of the transaction.

    The answer is 422 for a wrong value: an amount of zero, a negative amount, an amount with
    decimals, or a kind that is not `expense` or `income`. A transfer is not possible in this route.
    The answer is also 422 when the person has no category with the ID of the body, and when the
    category has a different kind.

    The answer is 404 when the account does not exist, and also when the person is not a member of it.
    The answer is 403 when the person is a reader of the account.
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
