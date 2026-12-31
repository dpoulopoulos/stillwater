from app.exceptions.base_exceptions import ServiceError


class EmailNotVerifiedError(ServiceError):
    """Tell that a sign-in gave no email address that the provider verified.

    The app sends emails to this address, so it must be the address of the person.
    """

    def __init__(self) -> None:
        super().__init__(
            "The sign-in gave no verified email address. Verify your email address at the provider, then sign in again."
        )
