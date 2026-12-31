import smtplib
import ssl
from email.message import EmailMessage

from app.settings import get_settings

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
