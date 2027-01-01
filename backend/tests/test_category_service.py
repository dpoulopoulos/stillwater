import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.exceptions import (
    CategoryHasChildrenError,
    CategoryKindMismatchError,
    CategoryNameTakenError,
    CategoryNotFoundError,
    CategoryParentIsChildError,
    CategoryParentNotFoundError,
)
from app.models.category import Category, CategoryCreate, CategoryKind, CategoryPublic, CategoryUpdate
from app.models.user import User
from app.services.category import CategoryService


def new_category(
    name: str = "Food", kind: CategoryKind = CategoryKind.EXPENSE, parent: CategoryPublic | None = None
) -> CategoryCreate:
    """Give the values of a new category, as a client sends them. With a parent, the category is its child."""
    return CategoryCreate(name=name, kind=kind, parent_id=None if parent is None else parent.id)


def to_name(name: str) -> CategoryUpdate:
    """Give the change of a category to the name, as a client sends it."""
    return CategoryUpdate(name=name)


def names_of(session: Session, user: User) -> list[str]:
    """Give the name of each category of the person, as the database has it, in the order of the alphabet."""
    session.expire_all()
    return sorted(session.exec(select(Category.name).where(Category.user_id == user.id)).all())


def test_create_makes_a_top_category(session: Session, category_service: CategoryService, stored_ada: User) -> None:
    created = category_service.create(stored_ada, new_category("Gifts", CategoryKind.INCOME))

    session.expire_all()
    row = session.exec(select(Category).where(Category.id == created.id)).one()
    assert (row.user_id, row.parent_id, row.name, row.kind) == (stored_ada.id, None, "Gifts", CategoryKind.INCOME)


def test_create_makes_a_child(session: Session, category_service: CategoryService, stored_ada: User) -> None:
    food = category_service.create(stored_ada, new_category())

    created = category_service.create(stored_ada, new_category("Groceries", parent=food))

    session.expire_all()
    row = session.exec(select(Category).where(Category.id == created.id)).one()
    assert (row.user_id, row.parent_id, row.name, row.kind) == (stored_ada.id, food.id, "Groceries", "expense")


def test_create_gives_the_category_as_the_client_sees_it(category_service: CategoryService, stored_ada: User) -> None:
    food = category_service.create(stored_ada, new_category())

    created = category_service.create(stored_ada, new_category("Groceries", parent=food))

    assert isinstance(created.id, uuid.UUID)
    assert (created.name, created.kind, created.parent_id) == ("Groceries", CategoryKind.EXPENSE, food.id)
    assert datetime.now(UTC) - created.created_at < timedelta(minutes=1)
    assert food.parent_id is None


def test_the_service_commits_the_new_category(
    session: Session, category_service: CategoryService, stored_ada: User
) -> None:
    created = category_service.create(stored_ada, new_category())

    # A rollback removes only the changes after the last commit.
    session.rollback()
    assert session.exec(select(Category).where(Category.id == created.id)).one().name == "Food"


def test_create_refuses_a_parent_that_does_not_exist(
    session: Session, category_service: CategoryService, stored_ada: User
) -> None:
    with pytest.raises(CategoryParentNotFoundError):
        category_service.create(stored_ada, CategoryCreate(name="Groceries", kind="expense", parent_id=uuid.uuid4()))

    assert names_of(session, stored_ada) == []


def test_create_refuses_a_parent_of_a_different_person(
    session: Session, category_service: CategoryService, stored_ada: User, stored_grace: User
) -> None:
    of_ada = category_service.create(stored_ada, new_category())

    # The same error as for a parent that does not exist, so a stranger learns nothing.
    with pytest.raises(CategoryParentNotFoundError):
        category_service.create(stored_grace, new_category("Groceries", parent=of_ada))

    assert names_of(session, stored_grace) == []
    assert names_of(session, stored_ada) == ["Food"]


def test_create_refuses_a_child_with_a_different_kind_than_its_parent(
    session: Session, category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())

    with pytest.raises(CategoryKindMismatchError):
        category_service.create(stored_ada, new_category("Refunds", CategoryKind.INCOME, parent=food))

    assert names_of(session, stored_ada) == ["Food"]


def test_create_refuses_a_parent_that_is_a_child(
    session: Session, category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())
    groceries = category_service.create(stored_ada, new_category("Groceries", parent=food))

    with pytest.raises(CategoryParentIsChildError):
        category_service.create(stored_ada, new_category("Fruit", parent=groceries))

    assert names_of(session, stored_ada) == ["Food", "Groceries"]


@pytest.mark.parametrize("name", ["Food", "food", "FOOD"])
def test_create_refuses_a_second_top_category_with_the_same_name(
    session: Session, category_service: CategoryService, stored_ada: User, name: str
) -> None:
    category_service.create(stored_ada, new_category())

    # The kind makes no difference.
    with pytest.raises(CategoryNameTakenError):
        category_service.create(stored_ada, new_category(name, CategoryKind.INCOME))

    assert names_of(session, stored_ada) == ["Food"]


@pytest.mark.parametrize("name", ["Groceries", "groceries"])
def test_create_refuses_a_second_child_of_a_parent_with_the_same_name(
    session: Session, category_service: CategoryService, stored_ada: User, name: str
) -> None:
    food = category_service.create(stored_ada, new_category())
    category_service.create(stored_ada, new_category("Groceries", parent=food))

    with pytest.raises(CategoryNameTakenError):
        category_service.create(stored_ada, new_category(name, parent=food))

    assert names_of(session, stored_ada) == ["Food", "Groceries"]


def test_a_name_is_free_below_a_different_parent_and_at_the_top(
    session: Session, category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())
    housing = category_service.create(stored_ada, new_category("Housing"))
    category_service.create(stored_ada, new_category("Other", parent=food))

    category_service.create(stored_ada, new_category("Other", parent=housing))
    category_service.create(stored_ada, new_category("Other"))

    assert names_of(session, stored_ada) == ["Food", "Housing", "Other", "Other", "Other"]


def test_two_persons_can_have_a_category_with_the_same_name(
    category_service: CategoryService, stored_ada: User, stored_grace: User
) -> None:
    of_ada = category_service.create(stored_ada, new_category())

    of_grace = category_service.create(stored_grace, new_category())

    assert of_grace.id != of_ada.id


def test_create_refuses_a_name_that_a_parallel_request_took_first(
    session: Session, category_service: CategoryService, late_category_service: CategoryService, stored_ada: User
) -> None:
    category_service.create(stored_ada, new_category())

    # The search of this service finds no category with the name, as the search of a parallel request does.
    with pytest.raises(CategoryNameTakenError):
        late_category_service.create(stored_ada, new_category("food"))

    assert names_of(session, stored_ada) == ["Food"]
    # The session is not broken, so the service works after the refusal.
    assert len(category_service.list_for_user(stored_ada)) == 1


def test_create_refuses_a_parent_that_a_parallel_request_removed(
    session: Session,
    category_service: CategoryService,
    category_service_with_removed_parent: CategoryService,
    stored_ada: User,
) -> None:
    # The commit of this category makes the row of the user final.
    category_service.create(stored_ada, new_category())

    # The search of this service finds the parent, and then the database has no row for it.
    with pytest.raises(CategoryParentNotFoundError):
        category_service_with_removed_parent.create(
            stored_ada, CategoryCreate(name="Groceries", kind="expense", parent_id=uuid.uuid4())
        )

    assert names_of(session, stored_ada) == ["Food"]
    assert len(category_service.list_for_user(stored_ada)) == 1


def test_create_does_not_hide_a_refusal_of_the_database_with_a_different_cause(
    category_service: CategoryService, removed_user: User
) -> None:
    # The database refuses the row, because it has no row for the user.
    with pytest.raises(IntegrityError, match="fk_category_user_id_user"):
        category_service.create(removed_user, new_category())


def test_list_for_user_gives_each_top_category_with_its_children(
    category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())
    groceries = category_service.create(stored_ada, new_category("Groceries", parent=food))
    restaurants = category_service.create(stored_ada, new_category("Restaurants", parent=food))
    salary = category_service.create(stored_ada, new_category("Salary", CategoryKind.INCOME))

    tree = category_service.list_for_user(stored_ada)

    assert [(top.id, top.children) for top in tree] == [(food.id, [groceries, restaurants]), (salary.id, [])]
    assert [(top.name, top.kind, top.parent_id, top.created_at) for top in tree] == [
        ("Food", CategoryKind.EXPENSE, None, food.created_at),
        ("Salary", CategoryKind.INCOME, None, salary.created_at),
    ]


def test_list_for_user_sorts_each_level_by_name_and_ignores_the_case_of_the_letters(
    category_service: CategoryService, stored_ada: User
) -> None:
    tops = {name: category_service.create(stored_ada, new_category(name)) for name in ["transport", "Food", "health"]}
    for name in ["taxi", "Fuel", "bus"]:
        category_service.create(stored_ada, new_category(name, parent=tops["transport"]))

    tree = category_service.list_for_user(stored_ada)

    assert [top.name for top in tree] == ["Food", "health", "transport"]
    assert [child.name for child in tree[2].children] == ["bus", "Fuel", "taxi"]


@pytest.mark.parametrize(
    ("kind", "names"),
    [
        (CategoryKind.EXPENSE, [("Food", ["Groceries"]), ("Leisure", [])]),
        (CategoryKind.INCOME, [("Work", ["Salary"])]),
        (None, [("Food", ["Groceries"]), ("Leisure", []), ("Work", ["Salary"])]),
    ],
)
def test_list_for_user_with_a_kind_gives_only_the_categories_of_that_kind(
    category_service: CategoryService, stored_ada: User, kind: CategoryKind | None, names: list[tuple[str, list[str]]]
) -> None:
    food = category_service.create(stored_ada, new_category())
    category_service.create(stored_ada, new_category("Groceries", parent=food))
    category_service.create(stored_ada, new_category("Leisure"))
    work = category_service.create(stored_ada, new_category("Work", CategoryKind.INCOME))
    category_service.create(stored_ada, new_category("Salary", CategoryKind.INCOME, parent=work))

    tree = category_service.list_for_user(stored_ada, kind)

    assert [(top.name, [child.name for child in top.children]) for top in tree] == names


def test_list_for_user_does_not_give_the_categories_of_another_person(
    category_service: CategoryService, stored_ada: User, stored_grace: User
) -> None:
    category_service.create(stored_ada, new_category("Of Ada"))
    of_grace = category_service.create(stored_grace, new_category("Of Grace"))

    assert [top.id for top in category_service.list_for_user(stored_grace)] == [of_grace.id]


def test_list_for_user_gives_nothing_for_a_person_with_no_categories(
    category_service: CategoryService, stored_ada: User, stored_grace: User
) -> None:
    category_service.create(stored_ada, new_category())

    assert category_service.list_for_user(stored_grace) == []


def test_update_changes_the_name(session: Session, category_service: CategoryService, stored_ada: User) -> None:
    food = category_service.create(stored_ada, new_category())

    changed = category_service.update(stored_ada, food.id, to_name("Eating"))

    assert changed == food.model_copy(update={"name": "Eating"})
    assert names_of(session, stored_ada) == ["Eating"]


def test_update_changes_the_name_of_a_child_and_keeps_its_parent(
    category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())
    groceries = category_service.create(stored_ada, new_category("Groceries", parent=food))

    changed = category_service.update(stored_ada, groceries.id, to_name("Supermarket"))

    assert (changed.name, changed.parent_id, changed.kind) == ("Supermarket", food.id, CategoryKind.EXPENSE)


def test_the_service_commits_the_change(session: Session, category_service: CategoryService, stored_ada: User) -> None:
    food = category_service.create(stored_ada, new_category())

    category_service.update(stored_ada, food.id, to_name("Eating"))

    session.rollback()
    assert names_of(session, stored_ada) == ["Eating"]


@pytest.mark.parametrize("name", ["Food", "food", "FOOD"])
def test_update_can_keep_the_name_or_change_only_the_case_of_its_letters(
    category_service: CategoryService, stored_ada: User, name: str
) -> None:
    food = category_service.create(stored_ada, new_category())

    # The category that has the name is the category that changes.
    assert category_service.update(stored_ada, food.id, to_name(name)).name == name


@pytest.mark.parametrize("name", ["Housing", "housing"])
def test_update_refuses_a_name_that_a_sibling_has(
    session: Session, category_service: CategoryService, stored_ada: User, name: str
) -> None:
    food = category_service.create(stored_ada, new_category())
    category_service.create(stored_ada, new_category("Housing"))

    with pytest.raises(CategoryNameTakenError):
        category_service.update(stored_ada, food.id, to_name(name))

    assert names_of(session, stored_ada) == ["Food", "Housing"]


def test_update_permits_a_name_that_a_child_of_a_different_parent_has(
    session: Session, category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())
    housing = category_service.create(stored_ada, new_category("Housing"))
    category_service.create(stored_ada, new_category("Other", parent=food))
    rent = category_service.create(stored_ada, new_category("Rent", parent=housing))

    category_service.update(stored_ada, rent.id, to_name("Other"))

    assert names_of(session, stored_ada) == ["Food", "Housing", "Other", "Other"]


def test_update_refuses_a_name_that_a_parallel_request_took_first(
    session: Session, category_service: CategoryService, late_category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())
    category_service.create(stored_ada, new_category("Housing"))

    # The search of this service finds no category with the name, as the search of a parallel request does.
    with pytest.raises(CategoryNameTakenError):
        late_category_service.update(stored_ada, food.id, to_name("housing"))

    assert names_of(session, stored_ada) == ["Food", "Housing"]
    # The session is not broken, so the service works after the refusal.
    assert category_service.update(stored_ada, food.id, to_name("Eating")).name == "Eating"


def test_update_refuses_a_category_of_a_different_person(
    session: Session, category_service: CategoryService, stored_ada: User, stored_grace: User
) -> None:
    of_ada = category_service.create(stored_ada, new_category())

    with pytest.raises(CategoryNotFoundError):
        category_service.update(stored_grace, of_ada.id, to_name("Taken"))

    assert names_of(session, stored_ada) == ["Food"]


def test_update_refuses_a_category_that_does_not_exist(category_service: CategoryService, stored_ada: User) -> None:
    with pytest.raises(CategoryNotFoundError):
        category_service.update(stored_ada, uuid.uuid4(), to_name("Eating"))


def test_a_stranger_cannot_tell_a_category_of_another_person_from_one_that_does_not_exist(
    category_service: CategoryService, stored_ada: User, stored_grace: User
) -> None:
    of_ada = category_service.create(stored_ada, new_category())

    with pytest.raises(CategoryNotFoundError) as of_another_person:
        category_service.delete(stored_grace, of_ada.id)
    with pytest.raises(CategoryNotFoundError) as not_there:
        category_service.delete(stored_grace, uuid.uuid4())

    assert of_another_person.value.message == not_there.value.message


def test_delete_removes_a_top_category_with_no_children(
    session: Session, category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())
    category_service.create(stored_ada, new_category("Housing"))

    category_service.delete(stored_ada, food.id)

    assert names_of(session, stored_ada) == ["Housing"]


def test_delete_removes_a_child_and_keeps_its_parent(
    session: Session, category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())
    groceries = category_service.create(stored_ada, new_category("Groceries", parent=food))

    category_service.delete(stored_ada, groceries.id)

    assert names_of(session, stored_ada) == ["Food"]


def test_the_service_commits_the_delete(session: Session, category_service: CategoryService, stored_ada: User) -> None:
    food = category_service.create(stored_ada, new_category())

    category_service.delete(stored_ada, food.id)

    session.rollback()
    assert names_of(session, stored_ada) == []


def test_delete_refuses_a_category_that_has_children(
    session: Session, category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())
    category_service.create(stored_ada, new_category("Groceries", parent=food))

    with pytest.raises(CategoryHasChildrenError):
        category_service.delete(stored_ada, food.id)

    assert names_of(session, stored_ada) == ["Food", "Groceries"]


def test_after_the_delete_of_its_children_a_category_can_go(
    session: Session, category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())
    groceries = category_service.create(stored_ada, new_category("Groceries", parent=food))

    category_service.delete(stored_ada, groceries.id)
    category_service.delete(stored_ada, food.id)

    assert names_of(session, stored_ada) == []


def test_delete_refuses_a_category_that_got_a_child_from_a_parallel_request(
    session: Session, category_service: CategoryService, late_category_service: CategoryService, stored_ada: User
) -> None:
    food = category_service.create(stored_ada, new_category())
    category_service.create(stored_ada, new_category("Groceries", parent=food))

    # The search of this service finds no children, as the search of a parallel request does.
    with pytest.raises(CategoryHasChildrenError):
        late_category_service.delete(stored_ada, food.id)

    assert names_of(session, stored_ada) == ["Food", "Groceries"]
    # The session is not broken, so the service works after the refusal.
    assert len(category_service.list_for_user(stored_ada)) == 1


def test_delete_refuses_a_category_of_a_different_person(
    session: Session, category_service: CategoryService, stored_ada: User, stored_grace: User
) -> None:
    of_ada = category_service.create(stored_ada, new_category())

    with pytest.raises(CategoryNotFoundError):
        category_service.delete(stored_grace, of_ada.id)

    assert names_of(session, stored_ada) == ["Food"]


def test_delete_refuses_a_category_that_does_not_exist(category_service: CategoryService, stored_ada: User) -> None:
    with pytest.raises(CategoryNotFoundError):
        category_service.delete(stored_ada, uuid.uuid4())
