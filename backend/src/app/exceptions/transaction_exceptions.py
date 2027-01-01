from app.exceptions.base_exceptions import NotFoundError, ValidationError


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
