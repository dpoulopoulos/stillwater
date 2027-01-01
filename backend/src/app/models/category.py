import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import CheckConstraint, Column, Computed, ForeignKeyConstraint, Index, UniqueConstraint, Uuid, text
from sqlmodel import AutoString, Field, SQLModel

from app.models.checks import one_of
from app.models.mixins import CreatedAtMixin, PrimaryKeyMixin


class CategoryKind(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"


class Category(SQLModel, PrimaryKeyMixin, CreatedAtMixin, table=True):
    """What an expense was for, or where an income came from. Each person has a list of their own.

    The list has two levels. A top category has no parent. A child has a top category as its parent.
    """

    __table_args__ = (
        CheckConstraint(one_of("kind", CategoryKind), name="kind_valid"),
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="name_length"),
        # Without this rule, the foreign key below accepts a category that is its own parent.
        CheckConstraint("parent_id <> id", name="not_own_parent"),
        # The foreign key below needs a unique rule on the columns that it points to.
        UniqueConstraint("id", "top_id", "user_id", "kind"),
        # A child points to a row with the same owner and the same kind, so its parent has them too.
        # The `top_id` of a child is its parent. So the row that the child points to has its own ID as
        # `top_id`, and only a top category has that. Thus a child cannot be a parent.
        # A top category has no parent, and Postgres does not check a key with an empty column.
        # The key has no delete rule, so the database refuses to remove a parent that has children.
        ForeignKeyConstraint(
            ["parent_id", "top_id", "user_id", "kind"],
            ["category.id", "category.top_id", "category.user_id", "category.kind"],
        ),
        # Two categories of one person with the same parent cannot have the same name, and the case of
        # the letters makes no difference. For this rule, two top categories have the same parent: none.
        # The rule is an index, because a unique constraint cannot use `lower`. The naming rules cannot
        # make a name for an index with an expression, so the name is here.
        # The app lists the categories of a person often, and this index makes that list fast too.
        Index(
            "uq_category_user_id_parent_id_name_lower",
            "user_id",
            "parent_id",
            text("lower(name)"),
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
    )

    # When the user goes, the categories of the user go too.
    user_id: uuid.UUID = Field(foreign_key="user.id", ondelete="CASCADE")
    # Empty for a top category.
    parent_id: uuid.UUID | None = None
    # The top category of the row: the parent of a child, and the row itself for a top category.
    # Postgres calculates the value, so do not set it. It is empty until the row is in the database.
    top_id: uuid.UUID | None = Field(
        default=None, sa_column=Column(Uuid, Computed("COALESCE(parent_id, id)", persisted=True), nullable=False)
    )
    name: str
    # Text with a check rule, for the same reason as the type of an account.
    kind: CategoryKind = Field(sa_type=AutoString)


# The spaces at the two ends go first. Then the name must have 1 to 100 characters.
CategoryName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class CategoryCreate(BaseModel):
    """What a client sends to make a category. Values that break a rule do not make this object."""

    name: CategoryName
    # A child must have the kind of its parent.
    kind: CategoryKind
    # Empty for a top category. For a child, the ID of a top category of the same person.
    parent_id: uuid.UUID | None = None


class CategoryUpdate(BaseModel):
    """What a client sends to change a category. Only the name can change."""

    # A field that is not in this list is refused, and not ignored, as for a change of an account.
    # So a client that sends `kind` or `parent_id` learns that the value did not change.
    model_config = ConfigDict(extra="forbid")

    name: CategoryName


class CategoryPublic(BaseModel):
    """What a client learns about one category."""

    id: uuid.UUID
    name: str
    kind: CategoryKind
    # Empty for a top category.
    parent_id: uuid.UUID | None
    created_at: datetime


class TopCategoryPublic(CategoryPublic):
    """A top category with its children, as the list of the categories gives it."""

    # In the order of the names. Empty for a top category with no children.
    children: list[CategoryPublic]
