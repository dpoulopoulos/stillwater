import uuid

from sqlalchemy import exists, func
from sqlmodel import Session, col, select

from app.models.category import Category, CategoryKind
from app.repositories.base import BaseRepository


class CategoryRepository(BaseRepository[Category]):
    """The queries on the category table."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Category)

    def list_by_user(self, user_id: uuid.UUID, kind: CategoryKind | None = None) -> list[Category]:
        """Give each category of the person, the top categories and the children. Sort them by name.

        With a kind, give only the categories of that kind. A child has the kind of its parent, so a
        parent and its children are all in the list, or all not in the list.
        """
        statement = (
            select(Category)
            .where(Category.user_id == user_id)
            # Without `lower`, the place of a capital letter depends on the settings of the database.
            # Children of two parents can have the same name, and the ID keeps their order the same each time.
            .order_by(func.lower(Category.name), col(Category.id))
        )
        if kind is not None:
            statement = statement.where(Category.kind == kind)
        return list(self.session.exec(statement).all())

    def get_by_id_and_user(self, category_id: uuid.UUID, user_id: uuid.UUID) -> Category | None:
        """Give the category with this ID, or `None` when the person has no category with this ID.

        The answer is also `None` for the category of a different person.
        """
        statement = select(Category).where(Category.id == category_id, Category.user_id == user_id)
        return self.session.exec(statement).first()

    def get_by_name(self, user_id: uuid.UUID, parent_id: uuid.UUID | None, name: str) -> Category | None:
        """Give the category of the person with this parent and this name, or `None` when there is none.

        Without a parent, the search is in the top categories. The case of the letters makes no
        difference, as for the unique rule of the table. The database permits one such row at most.
        """
        same_parent = col(Category.parent_id).is_(None) if parent_id is None else Category.parent_id == parent_id
        statement = select(Category).where(
            Category.user_id == user_id,
            same_parent,
            # The database changes the two names, so the result is the same as for the unique rule.
            func.lower(Category.name) == func.lower(name),
        )
        return self.session.exec(statement).first()

    def has_children(self, category_id: uuid.UUID) -> bool:
        """Tell if one category or more has this category as its parent."""
        return self.session.exec(select(exists().where(col(Category.parent_id) == category_id))).one()
