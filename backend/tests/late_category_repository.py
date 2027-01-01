import uuid

from sqlmodel import Session

from app.models.category import Category
from app.repositories.category import CategoryRepository


class LateCategoryRepository(CategoryRepository):
    """A repository that does not see, at its first search, what a parallel request wrote.

    It acts as the database does for the second of two parallel requests: the search finds no row,
    and then the other request saves its row. The first search of a name finds no category, and the
    first search of children finds none.
    """

    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.name_searches = 0
        self.children_searches = 0

    def get_by_name(self, user_id: uuid.UUID, parent_id: uuid.UUID | None, name: str) -> Category | None:
        self.name_searches += 1
        if self.name_searches == 1:
            return None
        return super().get_by_name(user_id, parent_id, name)

    def has_children(self, category_id: uuid.UUID) -> bool:
        self.children_searches += 1
        if self.children_searches == 1:
            return False
        return super().has_children(category_id)
