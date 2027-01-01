from app.exceptions.base_exceptions import ForbiddenError, NotFoundError, ValidationError


class TransactionNotFoundError(NotFoundError):
    """Tell that the account has no transaction with this ID.

    Only a member of the account gets this error. A person who is not a member gets `AccountNotFoundError`.
    """

    def __init__(self) -> None:
        super().__init__("The account has no transaction with this ID.")


class TransactionCategoryNotOwnError(ValidationError):
    """Tell that the person has no category with the ID that a transaction gives.

    The cause can be that the category does not exist, or that it is the category of a different person.
    The message is the same for the two causes, so a stranger does not learn that a category exists.
    """

    def __init__(self) -> None:
        super().__init__("You have no category with this ID. Use one of your own categories.")


class TransactionCategoryKindMismatchError(ValidationError):
    """Tell that the category of a transaction has a different kind than the transaction."""

    def __init__(self) -> None:
        super().__init__(
            "The category must have the kind of the transaction: an expense category for an expense, "
            "and an income category for an income."
        )


class TransferCounterAccountNotFoundError(NotFoundError):
    """Tell that the person has no account with the ID that a new transfer gives as its counter account.

    The cause can be that the account does not exist, or that the person is not a member of it.
    The message is the same for the two causes, so a stranger does not learn that an account exists.
    """

    def __init__(self) -> None:
        super().__init__("There is no counter account with this ID.")


class TransferAccountForbiddenError(ForbiddenError):
    """Tell that the person has no right to write in the second account of a transfer.

    A transfer changes the balance of two accounts. So a person who records, changes or removes one
    needs the right to write in the two. The account of the path has its own errors, and this error
    is for the other one.
    """

    def __init__(self) -> None:
        super().__init__(
            "You need the right to write in the two accounts of a transfer. You do not have it in the other account."
        )


class TransferSameAccountError(ValidationError):
    """Tell that the counter account of a transfer is the account that the money leaves."""

    def __init__(self) -> None:
        super().__init__("The counter account of a transfer must be a different account.")


class TransferCounterAmountRequiredError(ValidationError):
    """Tell that a transfer between two currencies has no counter amount.

    The app does not convert money. The person gives the amount that leaves and the amount that arrives.
    """

    def __init__(self) -> None:
        super().__init__(
            "The two accounts have different currencies. Give the amount that the counter account receives "
            "in `counter_amount`."
        )


class TransferCounterAmountNotAllowedError(ValidationError):
    """Tell that a transfer between two accounts with the same currency has a counter amount.

    The amount that arrives is then the amount that leaves, and a second amount can only be wrong.
    """

    def __init__(self) -> None:
        super().__init__("The two accounts have the same currency, so the transfer has no counter amount.")


class TransferCategoryError(ValidationError):
    """Tell that a change gives a category to a transfer. A transfer is not spending and not earning."""

    def __init__(self) -> None:
        super().__init__("A transfer has no category.")


class TransactionCounterAmountError(ValidationError):
    """Tell that a change gives a counter amount to an expense or to an income. They have one account only."""

    def __init__(self) -> None:
        super().__init__("Only a transfer has a counter amount.")
