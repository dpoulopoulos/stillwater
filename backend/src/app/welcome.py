"""The welcome email, which a person gets one time, when the app makes their user row."""

import logging
import uuid

from app.email_templates import render_email
from app.mail import send_email

logger = logging.getLogger(__name__)

WELCOME_SUBJECT = "Welcome to Stillwater"


def send_welcome_email(user_id: uuid.UUID, to: str, name: str | None) -> None:
    """Send the welcome email to a new user.

    This raises no error when the send fails. It writes the error to the log, with the ID of the
    user, and the user gets no email. There is no second try.

    This waits for the mail server. Run it as a background task, so the answer of the request goes
    out first.
    """
    # The templates greet the user by name. A provider does not always send a name.
    # An error from a template is a bug, so it is not in the `try`.
    body = render_email("welcome", WELCOME_SUBJECT, name=name)
    try:
        send_email(to, WELCOME_SUBJECT, body.text, body.html)
    except OSError, ValueError:
        # An `OSError` comes from the mail server, and a `ValueError` from an address that is not valid.
        logger.exception("The welcome email for the user %s was not sent.", user_id)
