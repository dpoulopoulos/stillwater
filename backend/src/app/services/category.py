import uuid

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.exceptions import (
    CategoryHasChildrenError,
    CategoryKindMismatchError,
    CategoryNameTakenError,
    CategoryNotFoundError,
    CategoryParentIsChildError,
    CategoryParentNotFoundError,
)
from app.models.category import (
    Category,
    CategoryCreate,
    CategoryKind,
    CategoryPublic,
    CategoryUpdate,
    TopCategoryPublic,
)
from app.models.user import User
from app.repositories.category import CategoryRepository


class CategoryService:
    """The rules for the categories. The service commits, and the repository does not.

    A category belongs to one person. Each method uses only the categories of the person who asks.
    """

    def __init__(self, session: Session, category_repository: CategoryRepository) -> None:
        self.session = session
        self.category_repository = category_repository

    def list_for_user(self, user: User, kind: CategoryKind | None = None) -> list[TopCategoryPublic]:
        """Give each top category of the person with its children. Each level is in the order of the names.

        With a kind, give only the categories of that kind.
        """
        categories = self.category_repository.list_by_user(user.id, kind)
        # The rows are in the order of the names, so the children of each parent are too.
        children: dict[uuid.UUID, list[CategoryPublic]] = {}
        for category in categories:
            if category.parent_id is not None:
                children.setdefault(category.parent_id, []).append(self._to_public(category))
        return [
            TopCategoryPublic(**self._to_public(category).model_dump(), children=children.get(category.id, []))
            for category in categories
            if category.parent_id is None
        ]

    def create(self, user: User, category_create: CategoryCreate) -> CategoryPublic:
        """Make a category for the person. With a parent, the category is a child of that top category.

        Raises:
            CategoryParentNotFoundError: If the person has no category with the ID of the parent.
            CategoryParentIsChildError: If the parent is a child. There are only two levels.
            CategoryKindMismatchError: If the kind is not the kind of the parent.
            CategoryNameTakenError: If a category of the person with the same parent already has the name.
        """
        # The rollback below removes the values of the row from the memory, so read the ID first.
        user_id = user.id
        parent_id, name = category_create.parent_id, category_create.name
        if parent_id is not None:
            self._refuse_a_wrong_parent(user_id, parent_id, category_create.kind)
        if self._name_is_taken(user_id, parent_id, name):
            raise CategoryNameTakenError()
        try:
            category = self.category_repository.save(
                Category(user_id=user_id, parent_id=parent_id, name=name, kind=category_create.kind)
            )
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            # A parallel request made a category with the name first.
            if self._name_is_taken(user_id, parent_id, name):
                raise CategoryNameTakenError() from None
            # A parallel request deleted the parent first.
            if parent_id is not None and self.category_repository.get_by_id_and_user(parent_id, user_id) is None:
                raise CategoryParentNotFoundError() from None
            # The cause was not one of the two.
            raise
        return self._to_public(category)

    def update(self, user: User, category_id: uuid.UUID, category_update: CategoryUpdate) -> CategoryPublic:
        """Change the name of a category of the person. The kind and the parent never change.

        Raises:
            CategoryNotFoundError: If the person has no category with this ID.
            CategoryNameTakenError: If a different category of the person with the same parent already has the name.
        """
        category = self._get_own(user, category_id)
        # The rollback below removes the values of the row from the memory, so read them first.
        user_id, parent_id, name = category.user_id, category.parent_id, category_update.name
        if self._name_is_taken(user_id, parent_id, name, own_id=category_id):
            raise CategoryNameTakenError()
        try:
            self.category_repository.update(category, {"name": name})
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            if not self._name_is_taken(user_id, parent_id, name, own_id=category_id):
                # The cause was not the name of a sibling.
                raise
            # A parallel request gave the name to a sibling first.
            raise CategoryNameTakenError() from None
        return self._to_public(category)

    def delete(self, user: User, category_id: uuid.UUID) -> None:
        """Remove a category of the person. A category that has children stays.

        Raises:
            CategoryNotFoundError: If the person has no category with this ID.
            CategoryHasChildrenError: If the category has children.
        """
        category = self._get_own(user, category_id)
        if self.category_repository.has_children(category_id):
            raise CategoryHasChildrenError()
        try:
            self.category_repository.delete(category)
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            if not self.category_repository.has_children(category_id):
                # The cause was not a child.
                raise
            # A parallel request gave the category a child first.
            raise CategoryHasChildrenError() from None

    def _get_own(self, user: User, category_id: uuid.UUID) -> Category:
        """Give the category with this ID, if it is a category of the person.

        Each method that changes or removes a category starts here. So the check of the owner is in
        this place, and in `_refuse_a_wrong_parent` for the parent of a new category.

        Raises:
            CategoryNotFoundError: If the category does not exist, or if it is the category of a different
                person. The error is the same for the two causes, so a stranger does not learn that a
                category exists.
        """
        category = self.category_repository.get_by_id_and_user(category_id, user.id)
        if category is None:
            raise CategoryNotFoundError()
        return category

    def _refuse_a_wrong_parent(self, user_id: uuid.UUID, parent_id: uuid.UUID, kind: CategoryKind) -> None:
        """Refuse a parent that a new category of the person with this kind cannot have.

        The database refuses such a parent too, but with no clear message.

        Raises:
            CategoryParentNotFoundError: If the parent does not exist, or if it is the category of a
                different person. The error is the same for the two causes.
            CategoryParentIsChildError: If the parent is a child.
            CategoryKindMismatchError: If the parent has a different kind.
        """
        parent = self.category_repository.get_by_id_and_user(parent_id, user_id)
        if parent is None:
            raise CategoryParentNotFoundError()
        if parent.parent_id is not None:
            raise CategoryParentIsChildError()
        if parent.kind != kind:
            raise CategoryKindMismatchError()

    def _name_is_taken(
        self, user_id: uuid.UUID, parent_id: uuid.UUID | None, name: str, own_id: uuid.UUID | None = None
    ) -> bool:
        """Tell if a category of the person with this parent has the name. The case of the letters is ignored.

        For a change of a name, give the ID of the category that changes. That category does not count,
        so it can keep its name, or change only the case of its letters.
        """
        holder = self.category_repository.get_by_name(user_id, parent_id, name)
        return holder is not None and holder.id != own_id

    @staticmethod
    def _to_public(category: Category) -> CategoryPublic:
        """Give the category as a client sees it."""
        return CategoryPublic(
            id=category.id,
            name=category.name,
            # The database gives the kind as plain text.
            kind=CategoryKind(category.kind),
            parent_id=category.parent_id,
            created_at=category.created_at,
        )
