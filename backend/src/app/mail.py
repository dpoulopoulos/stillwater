import smtplib
import ssl
from collections.abc import Callable, Mapping
from email.errors import MessageError
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import localtime, make_msgid

from app.settings import get_settings

# A sender takes a complete message, and gives it to a service that delivers it.
type Sender = Callable[[EmailMessage], None]

# The longest wait for the mail server: for the connection, and for each answer.
SMTP_TIMEOUT_SECONDS = 10


def send_by_smtp(message: EmailMessage) -> None:
    """Give a message to the mail server of the settings.

    This raises an `OSError` when the server does not answer in time, or when it refuses the
    login or the message.
    """
    settings = get_settings()
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT_SECONDS) as server:
        if settings.smtp_tls:
            # Without a context, smtplib does not check the certificate of the server. This one does.
            server.starttls(context=ssl.create_default_context())
        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        server.send_message(message)


# The sender that `send_email` uses. The tests put a fake one here, so they open no connection.
sender: Sender = send_by_smtp


def send_email(
    to: str, subject: str, text: str, html: str | None = None, images: Mapping[str, bytes] | None = None
) -> None:
    """Send an email with a subject and a plain text to one address.

    With `html`, the email has two parts that say the same. An email client shows the HTML, or the
    text when it cannot show HTML. This does not change the HTML, so the caller must escape each
    value that comes from a person.

    `images` are PNG pictures that the HTML shows. Each one has a name, and the HTML uses it as
    `<img src="cid:name">`. The pictures go in the email, so an email client shows them with no
    request to a server.

    This raises a `ValueError` when `to` is not one email address, when the subject has a second
    line, or when there are images and no HTML. It raises an `OSError` when the mail server does not accept the message.

    This waits for the mail server. In an `async` function, call it with `run_in_threadpool`, so
    the app can answer other requests in that time.
    """
    if images and html is None:
        raise ValueError("Only an email with HTML can show images.")
    settings = get_settings()
    try:
        # A second address, or a name in front of the address, raises here.
        receiver = Address(addr_spec=to)
    except (ValueError, MessageError) as error:
        raise ValueError("The receiver must be one email address, with no name.") from error
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = receiver
    # A line break in a header raises a `ValueError`. Thus the subject cannot add a header.
    message["Subject"] = subject
    # A mail server can refuse a message without these two, or put it in the spam folder.
    message["Date"] = localtime()
    message["Message-ID"] = make_msgid(domain=settings.email_from.rpartition("@")[2])
    message.set_content(text)
    if html is not None:
        # An email client prefers the last part that it can show, so the HTML comes after the text.
        message.add_alternative(html, subtype="html")
        html_part = message.get_body(("html",))
        assert isinstance(html_part, EmailMessage)
        for name, data in (images or {}).items():
            # The ID is how the HTML finds the picture. "inline" tells an email client that the
            # picture is a part of the content, and not a file for the person to save.
            html_part.add_related(data, maintype="image", subtype="png", cid=f"<{name}>", disposition="inline")
    sender(message)
