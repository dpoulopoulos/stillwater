import uuid

from fastapi import APIRouter, status

from app.api.deps import AccountServiceDep, CurrentUser
from app.models.account import AccountCreate, AccountPublic

# The docs do not learn these answers from the dependency that gives the user, so they are here.
router = APIRouter(
    prefix="/accounts",
    tags=["accounts"],
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Nobody is signed in."},
        status.HTTP_403_FORBIDDEN: {"description": "The sign-in gave no verified email address."},
    },
)


@router.post("", status_code=status.HTTP_201_CREATED)
def create(user: CurrentUser, account_service: AccountServiceDep, account_create: AccountCreate) -> AccountPublic:
    """Make an account. The signed-in person becomes its owner.

    The spaces at the two ends of the name go. The answer is 422 when the name is empty or longer than
    100 characters, when the type is not in the list, or when the currency is not an ISO 4217 code.
    """
    return account_service.create(user, account_create)


@router.get("")
def list_all(user: CurrentUser, account_service: AccountServiceDep) -> list[AccountPublic]:
    """Return the accounts where the signed-in person is a member, in the order of the names."""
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
