from collections.abc import Iterable

from app.models.category import Category
from app.repositories.category import CategoryRepository


class FailingCategoryRepository(CategoryRepository):
    """A repository that cannot write categories. It acts as the database does when a write of them fails."""

    def save_all(self, entities: Iterable[Category]) -> list[Category]:
        raise RuntimeError("The database did not write the categories.")
