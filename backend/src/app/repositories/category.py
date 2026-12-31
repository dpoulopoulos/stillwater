import uuid

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.models.category import Category
from app.repositories.base import BaseRepository


class CategoryRepository(BaseRepository[Category]):
    """The queries on the category table."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Category)

    def list_by_user(self, user_id: uuid.UUID) -> list[Category]:
        """Give each category of the person, the top categories and the children. Sort them by name."""
        statement = (
            select(Category)
            .where(Category.user_id == user_id)
            # Without `lower`, the place of a capital letter depends on the settings of the database.
            # Children of two parents can have the same name, and the ID keeps their order the same each time.
            .order_by(func.lower(Category.name), col(Category.id))
        )
        return list(self.session.exec(statement).all())
