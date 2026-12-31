"""The welcome email, which a person gets one time, when the app makes their user row."""

import logging
import uuid
from dataclasses import dataclass

from app.email_templates import load_image, render_email
from app.mail import send_email

logger = logging.getLogger(__name__)

WELCOME_SUBJECT = "Welcome to Stillwater"


@dataclass(frozen=True)
class Feature:
    """One thing that a person can do with the app: an icon, a title, and one short sentence.

    The sentence must fit on one line of the email, so keep it below 50 letters.
    """

    # The name of a picture in the image folder of the emails.
    icon: str
    title: str
    text: str


# The welcome email shows these. The sign-in screen of the frontend shows the same four, with longer sentences.
WELCOME_FEATURES = (
    Feature("wallet", "All your accounts", "Cash, current, savings, and credit cards."),
    Feature(
        "users",
        "Share what you choose",
        "Share an account or a household.",
    ),
    Feature("target", "Budgets and goals", "Set a monthly limit, and save for a target."),
    Feature("chart-pie", "The month on one page", "See where your money goes."),
)


def send_welcome_email(user_id: uuid.UUID, to: str, name: str | None) -> None:
    """Send the welcome email to a new user.

    This raises no error when the send fails. It writes the error to the log, with the ID of the
    user, and the user gets no email. There is no second try.

    This waits for the mail server. Run it as a background task, so the answer of the request goes
    out first.
    """
    # The templates greet the user by name. A provider does not always send a name.
    # An error from a template is a bug, so it is not in the `try`.
    body = render_email("welcome", WELCOME_SUBJECT, name=name, features=WELCOME_FEATURES)
    # A picture that is not there is a bug too.
    images = {feature.icon: load_image(feature.icon) for feature in WELCOME_FEATURES}
    try:
        send_email(to, WELCOME_SUBJECT, body.text, body.html, images)
    except OSError, ValueError:
        # An `OSError` comes from the mail server, and a `ValueError` from an address that is not valid.
        logger.exception("The welcome email for the user %s was not sent.", user_id)
