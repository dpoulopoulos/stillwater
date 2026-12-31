from email.message import EmailMessage


def text_of(message: EmailMessage) -> str:
    """Give the plain text of a message. It is the full message, or one of its two parts."""
    part = message.get_body(("plain",))
    assert part is not None
    return str(part.get_content())


def html_of(message: EmailMessage) -> str:
    """Give the HTML part of a message."""
    part = message.get_body(("html",))
    assert part is not None
    return str(part.get_content())
