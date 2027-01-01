import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, status

from app.api.deps import CategoryServiceDep, CurrentUser
from app.models.category import CategoryCreate, CategoryKind, CategoryPublic, CategoryUpdate, TopCategoryPublic

# The docs do not learn these answers from the dependency that gives the user, so they are here.
router = APIRouter(
    prefix="/categories",
    tags=["categories"],
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Nobody is signed in."},
        status.HTTP_403_FORBIDDEN: {"description": "The sign-in gave no verified email address."},
        status.HTTP_409_CONFLICT: {"description": "A different user has the email address of the sign-in."},
    },
)

# The answer of a route for one category, when the person has no category with the ID of the path.
NOT_FOUND_RESPONSE: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: {"description": "The person has no category with this ID."},
}

# The answer of a route that gives a name to a category, when a sibling already has the name.
NAME_TAKEN_RESPONSE: dict[int | str, dict[str, Any]] = {
    status.HTTP_409_CONFLICT: {
        "description": (
            "A different user has the email address of the sign-in, "
            "or a category with the same parent already has the name."
        )
    },
}


@router.get("")
def list_all(
    user: CurrentUser,
    category_service: CategoryServiceDep,
    kind: Annotated[CategoryKind | None, Query(description="Give only the categories of this kind.")] = None,
) -> list[TopCategoryPublic]:
    """Return the categories of the signed-in person as a tree.

    The list has the top categories, and each top category has its children. Each level is in the
    order of the names. A child has the kind of its parent, so `kind` keeps or removes a full branch.
    """
    return category_service.list_for_user(user, kind)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses=NAME_TAKEN_RESPONSE
    | {status.HTTP_404_NOT_FOUND: {"description": "The person has no category with the ID of the parent."}},
)
def create(user: CurrentUser, category_service: CategoryServiceDep, category_create: CategoryCreate) -> CategoryPublic:
    """Make a category for the signed-in person.

    Without `parent_id`, the category is a top category. With `parent_id`, it is a child of that top
    category. The spaces at the two ends of the name go.

    The answer is 422 when the name is empty or longer than 100 characters, or when the kind is not in
    the list. The answer is also 422 when the kind is not the kind of the parent, and when the parent
    is a child itself: there are only two levels.

    The answer is 404 when the parent does not exist, and also when it is the category of a different
    person.

    The answer is 409 when a category with the same parent already has the name. The case of the
    letters makes no difference. For this rule, all the top categories have the same parent, also when
    their kinds are different.
    """
    return category_service.create(user, category_create)


@router.patch("/{category_id}", responses=NOT_FOUND_RESPONSE | NAME_TAKEN_RESPONSE)
def update(
    user: CurrentUser, category_service: CategoryServiceDep, category_id: uuid.UUID, category_update: CategoryUpdate
) -> CategoryPublic:
    """Change the name of a category. The rules for the name are the same as for a new category.

    The kind and the parent cannot change. The answer is 422 when the body has a field that is not `name`.

    The answer is 404 when the category does not exist, and also when it is the category of a
    different person. The answer is 409 when a different category with the same parent has the name.
    """
    return category_service.update(user, category_id, category_update)


@router.delete(
    "/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=NOT_FOUND_RESPONSE
    | {
        status.HTTP_409_CONFLICT: {
            "description": "A different user has the email address of the sign-in, or the category has children."
        }
    },
)
def delete(user: CurrentUser, category_service: CategoryServiceDep, category_id: uuid.UUID) -> None:
    """Remove a category of the signed-in person.

    The answer is 409 when the category has children. Delete the children first.

    The answer is 404 when the category does not exist, and also when it is the category of a
    different person.
    """
    category_service.delete(user, category_id)
