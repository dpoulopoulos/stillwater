import uuid
from typing import Any

from fastapi import APIRouter, status

from app.api.deps import AccountServiceDep, CurrentUser
from app.models.account import (
    AccountCreate,
    AccountMemberCreate,
    AccountMemberPublic,
    AccountMemberUpdate,
    AccountPublic,
    AccountUpdate,
)

# The docs do not learn these answers from the dependency that gives the user, so they are here.
router = APIRouter(
    prefix="/accounts",
    tags=["accounts"],
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Nobody is signed in."},
        status.HTTP_403_FORBIDDEN: {"description": "The sign-in gave no verified email address."},
        status.HTTP_409_CONFLICT: {"description": "A different user has the email address of the sign-in."},
    },
)

# The answers of a route that only an owner can use.
OWNER_ONLY_RESPONSES: dict[int | str, dict[str, Any]] = {
    status.HTTP_403_FORBIDDEN: {
        "description": "The sign-in gave no verified email address, or the person is not an owner of the account."
    },
    status.HTTP_404_NOT_FOUND: {"description": "The person has no account with this ID."},
}


@router.post("", status_code=status.HTTP_201_CREATED)
def create(user: CurrentUser, account_service: AccountServiceDep, account_create: AccountCreate) -> AccountPublic:
    """Make an account. The signed-in person becomes its owner.

    The spaces at the two ends of the name go. The answer is 422 when the name is empty or longer than
    100 characters, when the type is not in the list, or when the currency is not an ISO 4217 code.

    `opening_balance` is what the account held before its first transaction. It is an integer of minor
    units, for example cents, and it is 0 when the body does not have it. It can be below zero, for
    example for a credit card with a debt. The answer is 422 when it is not an integer.
    """
    return account_service.create(user, account_create)


@router.get("")
def list_all(user: CurrentUser, account_service: AccountServiceDep) -> list[AccountPublic]:
    """Return the accounts where the signed-in person is a member, in the order of the names.

    Each account has its `balance`: the opening balance and each transaction of the account together.
    It is an integer of minor units, for example cents, in the currency of the account.
    """
    return account_service.list_for_user(user)


@router.get(
    "/{account_id}",
    responses={status.HTTP_404_NOT_FOUND: {"description": "The person has no account with this ID."}},
)
def get(user: CurrentUser, account_service: AccountServiceDep, account_id: uuid.UUID) -> AccountPublic:
    """Return one account of the signed-in person.

    The answer is 404 when the account does not exist, and also when the person is not a member of it.
    """
    return account_service.get(user, account_id)


@router.patch("/{account_id}", responses=OWNER_ONLY_RESPONSES)
def update(
    user: CurrentUser, account_service: AccountServiceDep, account_id: uuid.UUID, account_update: AccountUpdate
) -> AccountPublic:
    """Change the name, the type or the opening balance of an account. Only an owner can do this.

    A field that the body does not have stays as it is. The rules for the values are the same as for a
    new account, and the answer is 422 for a wrong value.

    A change of the opening balance changes the balance by the same amount.

    The currency cannot change, because the amounts of the account are in its currency. The answer is 422
    when the body has `currency`, or a different field that is not `name`, `type` or `opening_balance`.

    The answer is 404 when the account does not exist, and also when the person is not a member of it.
    The answer is 403 when the person is a member, but not an owner.
    """
    return account_service.update(user, account_id, account_update)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT, responses=OWNER_ONLY_RESPONSES)
def delete(user: CurrentUser, account_service: AccountServiceDep, account_id: uuid.UUID) -> None:
    """Remove an account for each of its members. Only an owner can do this.

    The answer is 404 when the account does not exist, and also when the person is not a member of it.
    The answer is 403 when the person is a member, but not an owner.
    """
    account_service.delete(user, account_id)


@router.get(
    "/{account_id}/members",
    responses={status.HTTP_404_NOT_FOUND: {"description": "The person has no account with this ID."}},
)
def list_members(
    user: CurrentUser, account_service: AccountServiceDep, account_id: uuid.UUID
) -> list[AccountMemberPublic]:
    """Return the members of an account, in the order of the emails. Each member can read the list.

    The answer is 404 when the account does not exist, and also when the person is not a member of it.
    """
    return account_service.list_members(user, account_id)


@router.post(
    "/{account_id}/members",
    status_code=status.HTTP_201_CREATED,
    responses=OWNER_ONLY_RESPONSES
    | {
        status.HTTP_404_NOT_FOUND: {
            "description": "The person has no account with this ID, or no user has the email of the body."
        },
        status.HTTP_409_CONFLICT: {
            "description": (
                "A different user has the email address of the sign-in, "
                "or the person with the email of the body is already a member of the account."
            )
        },
    },
)
def add_member(
    user: CurrentUser, account_service: AccountServiceDep, account_id: uuid.UUID, member_create: AccountMemberCreate
) -> AccountMemberPublic:
    """Give a person access to an account, with a role. Only an owner can do this.

    The email finds the person, and the case of its letters is ignored. The person must already have
    signed in to Stillwater. The access starts at once: the person does not accept an invitation.

    The answer is 404 when the account does not exist, and also when the person who asks is not a member
    of it. The answer is 403 when the person who asks is a member, but not an owner.

    The answer is 404, with a different message, when nobody with the email has signed in. The answer
    is 409 when the person with the email is already a member of the account.
    """
    return account_service.add_member(user, account_id, member_create)


# The answers that the two routes of one member share.
ONE_MEMBER_RESPONSES: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: {
        "description": "The person has no account with this ID, or the account has no member with this user ID."
    },
    status.HTTP_409_CONFLICT: {
        "description": (
            "A different user has the email address of the sign-in, "
            "or the action takes the last owner from the account."
        )
    },
}


@router.patch("/{account_id}/members/{user_id}", responses=OWNER_ONLY_RESPONSES | ONE_MEMBER_RESPONSES)
def update_member(
    user: CurrentUser,
    account_service: AccountServiceDep,
    account_id: uuid.UUID,
    user_id: uuid.UUID,
    member_update: AccountMemberUpdate,
) -> AccountMemberPublic:
    """Change the role of a member of an account. Only an owner can do this.

    An owner can change each member, also a different owner, and also themselves. The body has only
    `role`, and the answer is 422 for a different field.

    An account always has one owner or more. The answer is 409 when the change gives the last owner a
    lower role.

    The answer is 404 when the account does not exist, and also when the person who asks is not a member
    of it. The answer is 403 when the person who asks is a member, but not an owner. The answer is 404,
    with a different message, when the account has no member with this user ID.
    """
    return account_service.update_member(user, account_id, user_id, member_update)


@router.delete(
    "/{account_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=ONE_MEMBER_RESPONSES
    | {
        status.HTTP_403_FORBIDDEN: {
            "description": (
                "The sign-in gave no verified email address, "
                "or the person is not an owner and removes a different member."
            )
        },
    },
)
def remove_member(
    user: CurrentUser, account_service: AccountServiceDep, account_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    """Take the access to an account from a member.

    An owner can remove each member, also a different owner. Each member can remove themselves, with
    their own user ID: this is how a person leaves an account.

    An account always has one owner or more. The answer is 409 when the removal takes the last owner
    from the account.

    The answer is 404 when the account does not exist, and also when the person who asks is not a member
    of it. The answer is 403 when the person who asks is not an owner, and removes a different member.
    The answer is 404, with a different message, when the account has no member with this user ID.
    """
    account_service.remove_member(user, account_id, user_id)
