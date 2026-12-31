import jinja2
import pytest

from app.email_templates import render_email


def test_render_email_gives_the_text_and_the_html_with_the_values(sample_email: str) -> None:
    body = render_email(sample_email, "A subject", name="Ada")

    assert body.text == "Hello Ada."
    assert "Hello Ada." in body.html


def test_the_html_has_the_layout_of_each_email(sample_email: str) -> None:
    body = render_email(sample_email, "A subject", name="Ada")

    assert body.html.startswith("<!doctype html>")
    assert "<title>A subject</title>" in body.html
    # The name of the app is above the content, and the content has the style of a paragraph.
    assert body.html.index("Stillwater</td>") < body.html.index("Hello Ada.")
    assert '<p style="' in body.html


def test_the_html_escapes_a_value(sample_email: str) -> None:
    body = render_email(sample_email, "A subject", name="<b>Eve</b> & co")

    # A value from a person cannot add HTML to the email.
    assert "<b>Eve</b>" not in body.html
    assert "&lt;b&gt;Eve&lt;/b&gt; &amp; co" in body.html


def test_the_html_escapes_the_subject(sample_email: str) -> None:
    body = render_email(sample_email, "</title><script>", name="Ada")

    assert "<script>" not in body.html


def test_the_text_does_not_escape_a_value(sample_email: str) -> None:
    body = render_email(sample_email, "A subject", name="<b>Eve</b> & co")

    assert body.text == "Hello <b>Eve</b> & co."


def test_render_email_refuses_a_template_with_a_value_that_is_not_there(sample_email: str) -> None:
    # Without the error, the email has an empty place where the value must be.
    with pytest.raises(jinja2.UndefinedError):
        render_email(sample_email, "A subject")


def test_render_email_refuses_a_name_with_no_template() -> None:
    with pytest.raises(jinja2.TemplateNotFound):
        render_email("not-a-template", "A subject")
