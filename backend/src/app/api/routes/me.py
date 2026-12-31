from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastgate import User, current_user

from app.models.user import UserPublic

router = APIRouter(tags=["users"])


# The docs do not learn the 401 from the dependency, so it is here.
@router.get("/me", responses={status.HTTP_401_UNAUTHORIZED: {"description": "Nobody is signed in."}})
async def me(user: Annotated[User, Depends(current_user)]) -> UserPublic:
    """Return the signed-in user. The answer is 401 when nobody is signed in."""
    # For now the user is only in the session cookie, so this returns what the cookie holds.
    return UserPublic(email=user.email, name=user.name)
