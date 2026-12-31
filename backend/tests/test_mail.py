import smtplib
import ssl
from email.message import EmailMessage

import pytest

from app import mail
from tests.fake_smtp import FakeSmtp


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
