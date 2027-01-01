from app.exceptions.base_exceptions import ConflictError, NotFoundError, ValidationError


class CategoryNotFoundError(NotFoundError):
    """Tell that the person has no category with this ID.

    The cause can be that the category does not exist, or that it is the category of a different person.
    The message is the same for the two causes, so a stranger does not learn that a category exists.
    """

    def __init__(self) -> None:
        super().__init__("There is no category with this ID.")


class CategoryParentNotFoundError(NotFoundError):
    """Tell that the person has no category with the ID that a new category gives as its parent.

    The cause can be that the parent does not exist, or that it is the category of a different person.
    The message is the same for the two causes, as for `CategoryNotFoundError`.
    """

    def __init__(self) -> None:
        super().__init__("There is no category with the ID of the parent.")


class CategoryKindMismatchError(ValidationError):
    """Tell that a new child has a different kind than its parent. A child has the kind of its parent."""

    def __init__(self) -> None:
        super().__init__("A child must have the kind of its parent.")


class CategoryParentIsChildError(ValidationError):
    """Tell that the parent of a new category is a child itself. The categories have only two levels."""

    def __init__(self) -> None:
        super().__init__("The parent is a child of a different category. A child cannot be a parent.")


class CategoryNameTakenError(ConflictError):
    """Tell that a category of the person with the same parent already has the name.

    The case of the letters makes no difference. For this rule, two top categories have the same parent: none.
    """

    def __init__(self) -> None:
        super().__init__("A category with this name is already there. Give a different name.")


class CategoryHasChildrenError(ConflictError):
    """Tell that a delete is for a category that has children. A child cannot stay without its parent."""

    def __init__(self) -> None:
        super().__init__("This category has children. Delete its children first.")
