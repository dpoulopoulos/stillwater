from pydantic import BaseModel


class UserPublic(BaseModel):
    """What a client learns about a user.

    Google does not always send a value, so each field can be empty.
    """

    email: str | None
    name: str | None
