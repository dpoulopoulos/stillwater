"""The columns that more than one table has. A table class gets a column when it inherits the mixin."""

import uuid
from datetime import UTC, datetime

from sqlmodel import Field


class PrimaryKeyMixin:
    # The app makes the ID, so the app knows it before the row is in the database.
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class CreatedAtMixin:
    # The time when the app made the row. SQLModel keeps the time zone of a `datetime`.
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
