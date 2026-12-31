from fastapi import APIRouter, status

from app.api.deps import CurrentUser
from app.models.user import UserPublic

router = APIRouter(tags=["users"])


# The docs do not learn these answers from the dependency, so they are here.
@router.get(
    "/me",
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Nobody is signed in."},
        status.HTTP_403_FORBIDDEN: {"description": "The sign-in gave no verified email address."},
        status.HTTP_409_CONFLICT: {"description": "A different user has the email address of the sign-in."},
    },
)
def me(user: CurrentUser) -> UserPublic:
    """Return the signed-in user, as the database has it.

    The answer is 401 when nobody is signed in, and 403 when the sign-in gave no verified email address.
    The answer is 409 when a different user has the email address of the sign-in.
    """
    return UserPublic(id=user.id, email=user.email, name=user.name)
