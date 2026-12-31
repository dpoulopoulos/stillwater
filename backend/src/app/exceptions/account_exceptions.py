from app.exceptions.base_exceptions import ConflictError, ForbiddenError, NotFoundError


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


class MemberEmailNotFoundError(NotFoundError):
    """Tell that no user has the email that an owner gave to share an account.

    Only a person who signed in before can become a member. There are no invitations.
    """

    def __init__(self) -> None:
        super().__init__("Nobody with this email has signed in to Stillwater.")


class MemberExistsError(ConflictError):
    """Tell that the person is already a member of the account. A person has one role for each account."""

    def __init__(self) -> None:
        super().__init__("This person is already a member of the account.")
