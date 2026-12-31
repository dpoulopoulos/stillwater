"""The templates of the emails.

Each email has two files in `templates/email`, with the name of the email: an `.html` file and a
`.txt` file. The two files say the same. The HTML file extends `base.html`, which has the look that
each email has.

The pictures of the emails are PNG files in `templates/email/images`. Each one has an SVG file with
the same name, which is its source.
"""

from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

TEMPLATE_FOLDER = Path(__file__).parent / "templates" / "email"

IMAGE_FOLDER = TEMPLATE_FOLDER / "images"

environment = Environment(
    loader=FileSystemLoader(TEMPLATE_FOLDER),
    # Jinja escapes each value in an HTML file, and no value in a text file. Thus a value from a
    # person, such as a name, cannot add HTML to an email.
    autoescape=select_autoescape(["html"]),
    # A template that uses a value that is not there raises. Without this, the email has an empty
    # place where the value must be.
    undefined=StrictUndefined,
)


@dataclass(frozen=True)
class EmailBody:
    """The two forms of the content of one email. An email client shows one of them."""

    text: str
    html: str


def render_email(template: str, subject: str, /, **values: object) -> EmailBody:
    """Fill the two templates of an email with the values, and give the results.

    `template` is the name of the two files, with no extension. The subject is the title of the
    HTML, and a template can use it as `subject`.

    This raises a `jinja2.TemplateNotFound` when one of the two files is not there, and a
    `jinja2.UndefinedError` when a template uses a value that is not in `values`.
    """
    # The first two arguments have no keyword, so a template can have a value with the name `template`.
    values = {**values, "subject": subject}
    return EmailBody(
        text=environment.get_template(f"{template}.txt").render(values),
        html=environment.get_template(f"{template}.html").render(values),
    )


def load_image(name: str) -> bytes:
    """Give the PNG picture with this name, to send it with an email.

    This raises a `FileNotFoundError` when the picture is not there.
    """
    return (IMAGE_FOLDER / f"{name}.png").read_bytes()
