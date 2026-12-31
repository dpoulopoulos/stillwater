class ServiceError(Exception):
    """Tell that a service cannot do its work. It is the parent of each error of the app.

    A service raises these errors, and never `HTTPException`, because a service does not know about HTTP.
    """

    def __init__(self, message: str) -> None:
        """Keep the message. The client gets it in the answer, so write it for a person."""
        super().__init__(message)
        self.message = message


class NotFoundError(ServiceError):
    """Tell that a thing is not there."""


class ValidationError(ServiceError):
    """Tell that the input breaks a rule."""


class ConflictError(ServiceError):
    """Tell that a thing is already there."""


class ForbiddenError(ServiceError):
    """Tell that the person has no right to do the action. The app knows who the person is."""
