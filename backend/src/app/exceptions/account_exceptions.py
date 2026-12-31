from app.exceptions.base_exceptions import ForbiddenError, NotFoundError


class AccountNotFoundError(NotFoundError):
    """Tell that the person has no account with this ID.

    The cause can be that the account does not exist, or that the person is not a member of it.
    The message is the same for the two causes, so a stranger does not learn that an account exists.
    """

    def __init__(self) -> None:
        super().__init__("There is no account with this ID.")


class AccountActionForbiddenError(ForbiddenError):
    """Tell that the person is a member of the account, but the role of the person does not permit the action.

    Only a member gets this error. A person who is not a member gets `AccountNotFoundError`.
    """

    def __init__(self) -> None:
        super().__init__("Your role in this account does not permit this action.")
