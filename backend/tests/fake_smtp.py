import smtplib
import ssl
from email.message import EmailMessage
from types import TracebackType
from typing import Self


class FakeSmtp:
    """A stand-in for a mail server. Put `connect` in the place of `smtplib.SMTP`.

    Then the app opens no connection, and the fake keeps each step of the app.
    """

    def __init__(self) -> None:
        # The name of each step of the app, in order.
        self.steps: list[str] = []
        # The values of the steps.
        self.host = ""
        self.port = 0
        self.timeout = 0.0
        self.tls_context: ssl.SSLContext | None = None
        self.user = ""
        self.password = ""
        self.messages: list[EmailMessage] = []
        # Set this to true, and the server refuses each message.
        self.refuses_messages = False

    def connect(self, host: str, port: int, timeout: float) -> Self:
        self.steps.append("connect")
        self.host, self.port, self.timeout = host, port, timeout
        return self

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, error_type: type[BaseException] | None, error: BaseException | None, traceback: TracebackType | None
    ) -> None:
        self.steps.append("quit")

    def starttls(self, *, context: ssl.SSLContext) -> None:
        self.steps.append("starttls")
        self.tls_context = context

    def login(self, user: str, password: str) -> None:
        self.steps.append("login")
        self.user, self.password = user, password

    def send_message(self, message: EmailMessage) -> None:
        self.steps.append("send")
        if self.refuses_messages:
            raise smtplib.SMTPDataError(554, b"The server refused the message.")
        self.messages.append(message)
