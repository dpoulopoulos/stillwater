import uuid

from sqlmodel import Session

from app.models.category import Category, CategoryKind
from app.repositories.category import CategoryRepository


class RemovedParentCategoryRepository(CategoryRepository):
    """A repository that finds, at its first search by ID, a top category that is not in the database.

    It acts as the database does when a parallel request removes a parent: the search finds the row,
    and then the other request deletes it. The category that the first search gives is an expense.
    """

    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.searches = 0

    def get_by_id_and_user(self, category_id: uuid.UUID, user_id: uuid.UUID) -> Category | None:
        self.searches += 1
        if self.searches == 1:
            removed = Category(user_id=user_id, name="Removed", kind=CategoryKind.EXPENSE)
            removed.id = category_id
            return removed
        return super().get_by_id_and_user(category_id, user_id)
