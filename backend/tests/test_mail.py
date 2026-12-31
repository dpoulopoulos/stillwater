import smtplib
import ssl
from email.message import EmailMessage

import pytest

from app import mail
from tests.email_parts import html_of, images_of, text_of
from tests.fake_smtp import FakeSmtp

# Python reads this line before the fake sender of the tests replaces the real one.
REAL_SENDER = mail.sender


def test_smtp_sender_gives_the_message_to_the_server_of_the_settings(
    smtp: FakeSmtp, message: EmailMessage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMTP_HOST", "mail.example.com")
    monkeypatch.setenv("SMTP_PORT", "2525")

    mail.send_by_smtp(message)

    assert (smtp.host, smtp.port) == ("mail.example.com", 2525)
    assert smtp.messages == [message]


def test_smtp_sender_closes_the_connection(smtp: FakeSmtp, message: EmailMessage) -> None:
    mail.send_by_smtp(message)

    assert smtp.steps[-1] == "quit"


def test_smtp_sender_does_not_wait_forever_for_the_server(smtp: FakeSmtp, message: EmailMessage) -> None:
    mail.send_by_smtp(message)

    assert smtp.timeout == mail.SMTP_TIMEOUT_SECONDS


def test_smtp_sender_starts_tls_before_the_login_and_the_message(
    smtp: FakeSmtp, message: EmailMessage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMTP_TLS", "true")
    monkeypatch.setenv("SMTP_USER", "a-user")
    monkeypatch.setenv("SMTP_PASSWORD", "a-password")

    mail.send_by_smtp(message)

    assert smtp.steps == ["connect", "starttls", "login", "send", "quit"]


def test_smtp_sender_checks_the_certificate_of_the_server(
    smtp: FakeSmtp, message: EmailMessage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMTP_TLS", "true")

    mail.send_by_smtp(message)

    # The default context of smtplib checks nothing.
    assert smtp.tls_context is not None
    assert smtp.tls_context.verify_mode is ssl.CERT_REQUIRED
    assert smtp.tls_context.check_hostname is True


def test_smtp_sender_starts_no_tls_when_tls_is_off(
    smtp: FakeSmtp, message: EmailMessage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMTP_TLS", "false")

    mail.send_by_smtp(message)

    assert "starttls" not in smtp.steps


def test_smtp_sender_logs_in_with_the_user_name_and_the_password(
    smtp: FakeSmtp, message: EmailMessage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMTP_USER", "a-user")
    monkeypatch.setenv("SMTP_PASSWORD", "a-password")

    mail.send_by_smtp(message)

    assert (smtp.user, smtp.password) == ("a-user", "a-password")


@pytest.mark.parametrize("password", ["", "a-password"])
def test_smtp_sender_does_not_log_in_with_an_empty_user_name(
    smtp: FakeSmtp, message: EmailMessage, monkeypatch: pytest.MonkeyPatch, password: str
) -> None:
    monkeypatch.setenv("SMTP_USER", "")
    monkeypatch.setenv("SMTP_PASSWORD", password)

    mail.send_by_smtp(message)

    assert "login" not in smtp.steps


def test_smtp_sender_raises_when_the_server_refuses_the_message(smtp: FakeSmtp, message: EmailMessage) -> None:
    smtp.refuses_messages = True

    with pytest.raises(smtplib.SMTPException):
        mail.send_by_smtp(message)

    assert smtp.steps[-1] == "quit"


def test_send_email_sends_the_subject_and_the_text_to_the_address(outbox: list[EmailMessage]) -> None:
    mail.send_email("ada@example.com", "A subject", "A text.")

    [message] = outbox
    assert message["To"] == "ada@example.com"
    assert message["Subject"] == "A subject"
    assert message.get_content_type() == "text/plain"
    assert message.get_content() == "A text.\n"


def test_send_email_with_html_sends_the_html_and_the_text(outbox: list[EmailMessage]) -> None:
    mail.send_email("ada@example.com", "A subject", "A text.", "<p>A text.</p>")

    [message] = outbox
    # An email client shows one of the two parts: the HTML, or the text when it cannot show HTML.
    assert message.get_content_type() == "multipart/alternative"
    assert text_of(message) == "A text.\n"
    assert html_of(message) == "<p>A text.</p>\n"


def test_send_email_puts_the_html_after_the_text(outbox: list[EmailMessage]) -> None:
    mail.send_email("ada@example.com", "A subject", "A text.", "<p>A text.</p>")

    # An email client prefers the last part that it can show.
    assert [part.get_content_type() for part in outbox[0].iter_parts()] == ["text/plain", "text/html"]


def test_send_email_keeps_the_letters_of_the_html_that_are_not_ascii(outbox: list[EmailMessage]) -> None:
    mail.send_email("ada@example.com", "A subject", "Το ποσό είναι 5 €.", "<p>Το ποσό είναι 5 €.</p>")

    assert html_of(outbox[0]) == "<p>Το ποσό είναι 5 €.</p>\n"


def test_send_email_comes_from_the_sender_address_of_the_settings(
    outbox: list[EmailMessage], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EMAIL_FROM", "app@example.org")

    mail.send_email("ada@example.com", "A subject", "A text.")

    assert outbox[0]["From"] == "app@example.org"


def test_send_email_keeps_the_letters_that_are_not_ascii(outbox: list[EmailMessage]) -> None:
    mail.send_email("ada@example.com", "Καλώς ήρθες", "Το ποσό είναι 5 €.")

    assert outbox[0]["Subject"] == "Καλώς ήρθες"
    assert outbox[0].get_content() == "Το ποσό είναι 5 €.\n"


def test_send_email_carries_the_images_of_the_html(outbox: list[EmailMessage]) -> None:
    mail.send_email(
        "ada@example.com", "A subject", "A text.", '<img src="cid:a-picture">', {"a-picture": b"\x89PNG data"}
    )

    [message] = outbox
    assert images_of(message) == {"a-picture": b"\x89PNG data"}
    [image] = [part for part in message.walk() if part.get_content_maintype() == "image"]
    assert image.get_content_type() == "image/png"
    # An email client shows the picture in the content, and not as a file to save.
    assert image.get_content_disposition() == "inline"
    # The text and the HTML are there as before.
    assert text_of(message) == "A text.\n"
    assert html_of(message) == '<img src="cid:a-picture">\n'


def test_send_email_refuses_images_with_no_html(outbox: list[EmailMessage]) -> None:
    with pytest.raises(ValueError, match="HTML"):
        mail.send_email("ada@example.com", "A subject", "A text.", images={"a-picture": b"\x89PNG data"})

    assert outbox == []


def test_send_email_gives_the_message_a_date_and_an_id(
    outbox: list[EmailMessage], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EMAIL_FROM", "app@example.org")

    mail.send_email("ada@example.com", "A subject", "A text.")
    mail.send_email("ada@example.com", "A subject", "A text.")

    first, second = outbox
    assert first["Date"].datetime.tzinfo is not None
    # The ID has the domain of the sender address, and each message has its own.
    assert first["Message-ID"].endswith("@example.org>")
    assert first["Message-ID"] != second["Message-ID"]


@pytest.mark.parametrize(
    "to",
    [
        "",
        "not-an-address",
        "Ada <ada@example.com>",
        "ada@example.com, eve@example.com",
        "ada@example.com\nBcc: eve@example.com",
    ],
)
def test_send_email_refuses_all_but_one_plain_address(outbox: list[EmailMessage], to: str) -> None:
    with pytest.raises(ValueError, match="one email address"):
        mail.send_email(to, "A subject", "A text.")

    assert outbox == []


def test_send_email_refuses_a_subject_with_a_second_line(outbox: list[EmailMessage]) -> None:
    # A second line can add a header to the message, for example one more receiver.
    with pytest.raises(ValueError):
        mail.send_email("ada@example.com", "A subject\nBcc: eve@example.com", "A text.")

    assert outbox == []


def test_send_email_uses_the_smtp_sender() -> None:
    assert REAL_SENDER is mail.send_by_smtp


def test_send_email_goes_to_the_mail_server_with_the_smtp_sender(
    smtp: FakeSmtp, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mail, "sender", REAL_SENDER)

    mail.send_email("ada@example.com", "A subject", "A text.")

    [message] = smtp.messages
    assert message["To"] == "ada@example.com"
