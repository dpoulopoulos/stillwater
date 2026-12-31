import logging
import uuid
from email.message import EmailMessage

import pytest

from app import welcome
from tests.email_parts import html_of, images_of, text_of


def test_welcome_email_goes_to_the_address_of_the_user(outbox: list[EmailMessage], user_id: uuid.UUID) -> None:
    welcome.send_welcome_email(user_id, "ada@example.com", "Ada Lovelace")

    [message] = outbox
    assert message["To"] == "ada@example.com"
    assert message["Subject"] == "Welcome to Stillwater"


def test_welcome_email_says_that_the_account_is_ready(outbox: list[EmailMessage], user_id: uuid.UUID) -> None:
    welcome.send_welcome_email(user_id, "ada@example.com", "Ada Lovelace")

    [message] = outbox
    assert "Your Stillwater account is ready." in text_of(message)
    assert "Your Stillwater account is ready." in html_of(message)


def test_welcome_email_tells_what_a_person_can_do_with_the_app(outbox: list[EmailMessage], user_id: uuid.UUID) -> None:
    welcome.send_welcome_email(user_id, "ada@example.com", "Ada Lovelace")

    [message] = outbox
    assert len(welcome.WELCOME_FEATURES) == 4
    for feature in welcome.WELCOME_FEATURES:
        # The two parts say the same.
        assert f"- {feature.title}: {feature.text}\n" in text_of(message)
        assert f"{feature.title}</strong>" in html_of(message)
        assert feature.text in html_of(message)
        # A longer sentence takes two lines in the email.
        assert len(feature.text) < 50


def test_welcome_email_carries_an_icon_for_each_feature(outbox: list[EmailMessage], user_id: uuid.UUID) -> None:
    welcome.send_welcome_email(user_id, "ada@example.com", "Ada Lovelace")

    [message] = outbox
    images = images_of(message)
    assert set(images) == {"wallet", "users", "target", "chart-pie"}
    for feature in welcome.WELCOME_FEATURES:
        # The HTML shows the picture that the email carries.
        assert f'src="cid:{feature.icon}"' in html_of(message)
        assert images[feature.icon].startswith(b"\x89PNG")


def test_welcome_email_has_the_logo_above_the_content(outbox: list[EmailMessage], user_id: uuid.UUID) -> None:
    welcome.send_welcome_email(user_id, "ada@example.com", "Ada Lovelace")

    html = html_of(outbox[0])
    # The mark is a round box, and the name of the app comes after it.
    assert html.index("border-radius:50%") < html.index("Stillwater</td>") < html.index("<h1 ")


def test_welcome_email_greets_the_user_by_name(outbox: list[EmailMessage], user_id: uuid.UUID) -> None:
    welcome.send_welcome_email(user_id, "ada@example.com", "Ada Lovelace")

    [message] = outbox
    assert text_of(message).startswith("Hello Ada Lovelace,\n")
    assert "Hello Ada Lovelace,</p>" in html_of(message)


def test_welcome_email_greets_a_user_with_no_name(outbox: list[EmailMessage], user_id: uuid.UUID) -> None:
    welcome.send_welcome_email(user_id, "ada@example.com", None)

    [message] = outbox
    assert text_of(message).startswith("Hello,\n")
    assert "Hello,</p>" in html_of(message)


def test_welcome_email_has_the_layout_of_each_email(outbox: list[EmailMessage], user_id: uuid.UUID) -> None:
    welcome.send_welcome_email(user_id, "ada@example.com", "Ada Lovelace")

    html = html_of(outbox[0])
    assert html.startswith("<!doctype html>")
    assert "<title>Welcome to Stillwater</title>" in html
    assert "Welcome to Stillwater</h1>" in html


def test_welcome_email_escapes_the_name_in_the_html(outbox: list[EmailMessage], user_id: uuid.UUID) -> None:
    welcome.send_welcome_email(user_id, "ada@example.com", '<a href="https://example.com">Eve</a>')

    # The name comes from the provider. It cannot add a link to the email.
    [message] = outbox
    assert "<a " not in html_of(message)
    assert "&lt;a href=" in html_of(message)
    assert text_of(message).startswith('Hello <a href="https://example.com">Eve</a>,\n')


@pytest.mark.usefixtures("no_mail_server")
def test_a_failed_welcome_email_raises_no_error_and_goes_to_the_log(
    user_id: uuid.UUID, caplog: pytest.LogCaptureFixture
) -> None:
    welcome.send_welcome_email(user_id, "ada@example.com", "Ada Lovelace")

    [record] = caplog.records
    assert record.levelno == logging.ERROR
    assert str(user_id) in record.getMessage()
    # The log has the error of the mail server too.
    assert "ConnectionRefusedError: No mail server answers." in caplog.text


def test_a_welcome_email_to_a_bad_address_raises_no_error_and_goes_to_the_log(
    outbox: list[EmailMessage], user_id: uuid.UUID, caplog: pytest.LogCaptureFixture
) -> None:
    welcome.send_welcome_email(user_id, "not-an-address", "Ada Lovelace")

    assert outbox == []
    [record] = caplog.records
    assert record.levelno == logging.ERROR
