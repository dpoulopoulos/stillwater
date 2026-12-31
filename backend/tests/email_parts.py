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


def images_of(message: EmailMessage) -> dict[str, bytes]:
    """Give the pictures that a message carries for its HTML. The key is the content ID, with no brackets."""
    return {
        str(part["Content-ID"]).strip("<>"): part.get_content()
        for part in message.walk()
        if part.get_content_maintype() == "image"
    }
