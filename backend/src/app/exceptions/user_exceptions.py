from app.exceptions.base_exceptions import ConflictError, ServiceError


class EmailNotVerifiedError(ServiceError):
    """Tell that a sign-in gave no email address that the provider verified.

    The app sends emails to this address, so it must be the address of the person.
    """

    def __init__(self) -> None:
        super().__init__(
            "The sign-in gave no verified email address. Verify your email address at the provider, then sign in again."
        )


class EmailInUseError(ConflictError):
    """Tell that a sign-in gave an email address that a different user has.

    One email is for one user. This occurs when an address moves to a different account at the provider:
    the row of the first person still has the address.
    """

    def __init__(self) -> None:
        super().__init__("A different user of Stillwater already has the email address of this sign-in.")
