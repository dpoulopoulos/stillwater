from app.exceptions.base_exceptions import NotFoundError


class AccountNotFoundError(NotFoundError):
    """Tell that the person has no account with this ID.

    The cause can be that the account does not exist, or that the person is not a member of it.
    The message is the same for the two causes, so a stranger does not learn that an account exists.
    """

    def __init__(self) -> None:
        super().__init__("There is no account with this ID.")
