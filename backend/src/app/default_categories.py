"""The default set: the categories that a person gets one time, when the app makes their user row.

The set is in `default_categories.yaml`, so a person can change it with no change in the code.
"""

import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Self

import yaml
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError, model_validator

from app.models.category import Category, CategoryKind

DEFAULT_CATEGORIES_FILE = Path(__file__).parent / "default_categories.yaml"

# The spaces at the two ends go first. Then the name must have 1 to 100 characters, as in the database.
_Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def _first_repeated(names: Iterable[str]) -> str | None:
    """Give the first name that comes a second time, or `None` when each name is different.

    The case of the letters makes no difference, as for the unique rule of the database.
    """
    seen: set[str] = set()
    for name in names:
        if name.lower() in seen:
            return name
        seen.add(name.lower())
    return None


class DefaultCategory(BaseModel):
    """One top category of the default set, with the names of its children."""

    # A field that is not in this list is refused, and not ignored. So a typing error does not remove the children.
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: _Name
    children: tuple[_Name, ...] = ()

    @model_validator(mode="after")
    def _refuse_two_children_with_the_same_name(self) -> Self:
        repeated = _first_repeated(self.children)
        if repeated is not None:
            raise ValueError(f"The category `{self.name}` has two children with the name `{repeated}`.")
        return self


class DefaultCategories(BaseModel):
    """The default set: the top categories of each kind. A kind that the file does not have is empty."""

    # A kind that is not in this list is refused, and not ignored.
    model_config = ConfigDict(extra="forbid", frozen=True)

    expense: tuple[DefaultCategory, ...] = ()
    income: tuple[DefaultCategory, ...] = ()

    @model_validator(mode="after")
    def _refuse_two_top_categories_with_the_same_name(self) -> Self:
        # The kind makes no difference, as for the unique rule of the database.
        repeated = _first_repeated(top.name for top in (*self.expense, *self.income))
        if repeated is not None:
            raise ValueError(f"The set has two top categories with the name `{repeated}`.")
        return self


def load_default_categories(path: Path) -> DefaultCategories:
    """Read the default set from a YAML file. An empty file is a set with no categories.

    Raises:
        ValueError: If the file is not there, is not YAML, or breaks a rule of the set. The message
            names the file and the problem.
    """
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ValueError(f"The app cannot read the default set of categories in {path}: {error}") from error
    if content is None:
        return DefaultCategories()
    if not isinstance(content, dict):
        raise ValueError(f"The default set of categories in {path} must have the keys `expense` and `income`.")
    try:
        return DefaultCategories.model_validate(content)
    except ValidationError as error:
        # One line for each problem: the place in the file, then the problem.
        problems = "\n".join(
            f"- {'.'.join(str(part) for part in problem['loc']) or 'the set'}: {problem['msg']}"
            for problem in error.errors()
        )
        raise ValueError(f"The default set of categories in {path} breaks a rule:\n{problems}") from error


# The app reads the file one time, when Python imports this module. So with a file that breaks a
# rule, the app does not start. Without this, each first sign-in fails.
DEFAULT_CATEGORIES = load_default_categories(DEFAULT_CATEGORIES_FILE)


def default_categories(user_id: uuid.UUID) -> list[Category]:
    """Make the categories of the default set for the person. They are not in the database.

    Each parent comes before its children, because the database refuses a child with no parent.
    """
    categories: list[Category] = []
    for kind, tops in (
        (CategoryKind.EXPENSE, DEFAULT_CATEGORIES.expense),
        (CategoryKind.INCOME, DEFAULT_CATEGORIES.income),
    ):
        for default in tops:
            top = Category(user_id=user_id, name=default.name, kind=kind)
            categories.append(top)
            categories.extend(
                Category(user_id=user_id, parent_id=top.id, name=name, kind=kind) for name in default.children
            )
    return categories
