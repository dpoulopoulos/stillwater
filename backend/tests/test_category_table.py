import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import DateTime, inspect
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models.category import Category, CategoryKind
from app.models.user import User

# The foreign key from a child to its parent. It holds the rules for the two levels.
PARENT_KEY = "fk_category_parent_id_top_id_user_id_kind_category"
UNIQUE_NAME = "uq_category_user_id_parent_id_name_lower"


def categories_of(session: Session, user_id: uuid.UUID) -> list[Category]:
    """Give each category of the user, as the database has it."""
    session.expire_all()
    return list(session.exec(select(Category).where(Category.user_id == user_id)).all())


def test_the_database_keeps_a_category(session: Session, stored_ada: User) -> None:
    category = Category(user_id=stored_ada.id, name="Food", kind=CategoryKind.EXPENSE)
    session.add(category)
    session.flush()
    category_id = category.id
    # Remove the category from the memory of the session, so the next line reads the row of the database.
    session.expire_all()

    stored = session.exec(select(Category).where(Category.id == category_id)).one()

    assert isinstance(stored.id, uuid.UUID)
    assert (stored.user_id, stored.parent_id) == (stored_ada.id, None)
    assert (stored.name, stored.kind) == ("Food", CategoryKind.EXPENSE)
    assert datetime.now(UTC) - stored.created_at < timedelta(minutes=1)


def test_the_database_keeps_the_time_zone_of_created_at(session: Session) -> None:
    columns = {column["name"]: column for column in inspect(session.connection()).get_columns("category")}

    created_at = columns["created_at"]["type"]

    assert isinstance(created_at, DateTime)
    assert created_at.timezone is True


@pytest.mark.parametrize("kind", CategoryKind)
def test_the_database_accepts_each_kind_of_the_list(session: Session, stored_ada: User, kind: CategoryKind) -> None:
    category = Category(user_id=stored_ada.id, name="Food", kind=kind)
    session.add(category)
    session.flush()
    category_id = category.id
    session.expire_all()

    assert session.exec(select(Category).where(Category.id == category_id)).one().kind == kind


def test_the_database_refuses_a_kind_that_is_not_in_the_list(session: Session, stored_ada: User) -> None:
    # The type check does not permit this category. The database must refuse it too.
    session.add(Category(user_id=stored_ada.id, name="Food", kind="transfer"))  # type: ignore[arg-type]

    with pytest.raises(IntegrityError, match="ck_category_kind_valid"):
        session.flush()


@pytest.mark.parametrize("name", ["F", "F" * 100])
def test_the_database_accepts_a_name_of_1_to_100_characters(session: Session, stored_ada: User, name: str) -> None:
    session.add(Category(user_id=stored_ada.id, name=name, kind=CategoryKind.EXPENSE))
    session.flush()

    assert [category.name for category in categories_of(session, stored_ada.id)] == [name]


@pytest.mark.parametrize("name", ["", "F" * 101])
def test_the_database_refuses_a_name_that_is_empty_or_too_long(session: Session, stored_ada: User, name: str) -> None:
    session.add(Category(user_id=stored_ada.id, name=name, kind=CategoryKind.EXPENSE))

    with pytest.raises(IntegrityError, match="ck_category_name_length"):
        session.flush()


def test_a_category_needs_a_user_who_is_in_the_database(session: Session, user_id: uuid.UUID) -> None:
    session.add(Category(user_id=user_id, name="Food", kind=CategoryKind.EXPENSE))

    with pytest.raises(IntegrityError, match="fk_category_user_id_user"):
        session.flush()


def test_the_categories_go_when_their_user_goes(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    ada_id = stored_ada.id
    add_child(add_category(stored_ada, "Food", CategoryKind.EXPENSE), "Groceries")
    add_category(stored_ada, "Salary", CategoryKind.INCOME)
    add_category(stored_grace, "Food", CategoryKind.EXPENSE)

    session.delete(stored_ada)
    session.flush()

    assert categories_of(session, ada_id) == []
    # The categories of the other person stay.
    assert [category.name for category in categories_of(session, stored_grace.id)] == ["Food"]


def test_the_top_of_a_top_category_is_the_category_itself(
    stored_ada: User, add_category: Callable[[User, str, CategoryKind], Category]
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)

    assert food.top_id == food.id


def test_the_database_keeps_a_child(
    session: Session, stored_ada: User, add_category: Callable[[User, str, CategoryKind], Category]
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    child = Category(user_id=stored_ada.id, parent_id=food.id, name="Groceries", kind=CategoryKind.EXPENSE)
    session.add(child)
    session.flush()
    child_id = child.id
    session.expire_all()

    stored = session.exec(select(Category).where(Category.id == child_id)).one()

    assert (stored.parent_id, stored.top_id) == (food.id, food.id)


def test_the_database_refuses_a_child_of_a_child(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    groceries = add_child(add_category(stored_ada, "Food", CategoryKind.EXPENSE), "Groceries")
    session.add(Category(user_id=stored_ada.id, parent_id=groceries.id, name="Fruit", kind=CategoryKind.EXPENSE))

    with pytest.raises(IntegrityError, match=PARENT_KEY):
        session.flush()


def test_the_database_refuses_a_child_with_a_different_owner_than_its_parent(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    session.add(Category(user_id=stored_grace.id, parent_id=food.id, name="Groceries", kind=CategoryKind.EXPENSE))

    with pytest.raises(IntegrityError, match=PARENT_KEY):
        session.flush()


def test_the_database_refuses_a_child_with_a_different_kind_than_its_parent(
    session: Session, stored_ada: User, add_category: Callable[[User, str, CategoryKind], Category]
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    session.add(Category(user_id=stored_ada.id, parent_id=food.id, name="Refunds", kind=CategoryKind.INCOME))

    with pytest.raises(IntegrityError, match=PARENT_KEY):
        session.flush()


def test_the_database_refuses_a_parent_that_is_not_in_the_database(session: Session, stored_ada: User) -> None:
    session.add(Category(user_id=stored_ada.id, parent_id=uuid.uuid4(), name="Groceries", kind=CategoryKind.EXPENSE))

    with pytest.raises(IntegrityError, match=PARENT_KEY):
        session.flush()


def test_the_database_refuses_a_category_that_is_its_own_parent(session: Session, stored_ada: User) -> None:
    category = Category(user_id=stored_ada.id, name="Food", kind=CategoryKind.EXPENSE)
    category.parent_id = category.id
    session.add(category)

    with pytest.raises(IntegrityError, match="ck_category_not_own_parent"):
        session.flush()


def test_a_parent_cannot_become_a_child(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    add_child(food, "Groceries")
    housing = add_category(stored_ada, "Housing", CategoryKind.EXPENSE)
    # With this parent, the child of the category is a child of a child.
    food.parent_id = housing.id

    with pytest.raises(IntegrityError, match=PARENT_KEY):
        session.flush()


def test_a_top_category_with_no_children_can_become_a_child(
    session: Session, stored_ada: User, add_category: Callable[[User, str, CategoryKind], Category]
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    groceries = add_category(stored_ada, "Groceries", CategoryKind.EXPENSE)

    groceries.parent_id = food.id
    session.flush()

    # The database calculated the top again.
    session.expire_all()
    assert groceries.top_id == food.id


def test_the_kind_of_a_parent_cannot_change(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    add_child(food, "Groceries")
    # With this kind, the child has a different kind than its parent.
    food.kind = CategoryKind.INCOME

    with pytest.raises(IntegrityError, match=PARENT_KEY):
        session.flush()


def test_the_database_keeps_a_parent_that_has_children(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    add_child(food, "Groceries")
    # The key has no delete rule, so the database refuses to remove the parent.
    session.delete(food)

    with pytest.raises(IntegrityError, match=PARENT_KEY):
        session.flush()


@pytest.mark.parametrize("name", ["Food", "FOOD"])
@pytest.mark.parametrize("kind", CategoryKind)
def test_two_top_categories_of_one_person_cannot_have_the_same_name(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    name: str,
    kind: CategoryKind,
) -> None:
    add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    # The case of the letters makes no difference, and the kind makes none.
    session.add(Category(user_id=stored_ada.id, name=name, kind=kind))

    with pytest.raises(IntegrityError, match=UNIQUE_NAME):
        session.flush()


@pytest.mark.parametrize("name", ["Groceries", "groceries"])
def test_two_children_of_one_parent_cannot_have_the_same_name(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
    name: str,
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    add_child(food, "Groceries")
    session.add(Category(user_id=stored_ada.id, parent_id=food.id, name=name, kind=CategoryKind.EXPENSE))

    with pytest.raises(IntegrityError, match=UNIQUE_NAME):
        session.flush()


def test_children_of_two_parents_can_have_the_same_name(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    add_child(add_category(stored_ada, "Food", CategoryKind.EXPENSE), "Other")
    add_child(add_category(stored_ada, "Housing", CategoryKind.EXPENSE), "Other")

    assert len(categories_of(session, stored_ada.id)) == 4


def test_a_child_can_have_the_name_of_a_top_category(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)

    add_child(food, "Food")

    assert len(categories_of(session, stored_ada.id)) == 2


def test_two_people_can_have_a_category_with_the_same_name(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    add_category(stored_grace, "Food", CategoryKind.EXPENSE)

    assert len(categories_of(session, stored_ada.id)) == len(categories_of(session, stored_grace.id)) == 1


def test_the_database_keeps_the_capital_letters_of_a_name(session: Session, stored_ada: User) -> None:
    session.add(Category(user_id=stored_ada.id, name="Public Transport", kind=CategoryKind.EXPENSE))
    session.flush()

    # The unique rule compares the names in lowercase, and does not change them.
    assert [category.name for category in categories_of(session, stored_ada.id)] == ["Public Transport"]
