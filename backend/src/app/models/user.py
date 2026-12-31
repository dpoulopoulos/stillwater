import uuid

from pydantic import BaseModel
from sqlalchemy import Index, UniqueConstraint, text
from sqlmodel import SQLModel

from app.models.mixins import CreatedAtMixin, PrimaryKeyMixin


class User(SQLModel, PrimaryKeyMixin, CreatedAtMixin, table=True):
    """A person who signed in. `created_at` is the time of the first sign-in.

    The name of the table is `user`, a reserved word in Postgres. SQLAlchemy and Alembic put it in
    quotes. In SQL that you write by hand, write "user" with the quotes. Without them, Postgres
    reads the name of the database role.
    """

    __table_args__ = (
        # The issuer says who identified the person, for example Google. The subject is the ID of the
        # person at that issuer. An email can change, but these two values do not.
        UniqueConstraint("issuer", "subject"),
        # One email finds one person, and the case of the letters makes no difference. The rule is an
        # index, because a unique constraint cannot use `lower`. The naming rules cannot make a name
        # for an index with no plain column, so the name is here.
        Index("uq_user_email_lower", text("lower(email)"), unique=True),
    )

    issuer: str
    subject: str
    email: str
    name: str | None = None


class UserPublic(BaseModel):
    """What a client learns about a user.

    Google does not always send a name, so the name can be empty.
    """

    id: uuid.UUID
    email: str
    name: str | None
