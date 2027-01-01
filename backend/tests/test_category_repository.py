import uuid
from collections.abc import Callable

import pytest
from sqlmodel import Session

from app.models.category import Category, CategoryKind
from app.models.user import User
from app.repositories.category import CategoryRepository


def test_list_by_user_gives_each_category_of_the_person(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    groceries = add_child(food, "Groceries")
    salary = add_category(stored_ada, "Salary", CategoryKind.INCOME)

    categories = CategoryRepository(session).list_by_user(stored_ada.id)

    assert categories == [food, groceries, salary]


def test_list_by_user_does_not_give_the_categories_of_another_person(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    leisure = add_category(stored_grace, "Leisure", CategoryKind.EXPENSE)

    assert CategoryRepository(session).list_by_user(stored_grace.id) == [leisure]


def test_list_by_user_gives_nothing_for_a_person_with_no_categories(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    add_category(stored_ada, "Food", CategoryKind.EXPENSE)

    assert CategoryRepository(session).list_by_user(stored_grace.id) == []


def test_list_by_user_sorts_by_name_and_ignores_the_case_of_the_letters(
    session: Session, stored_ada: User, add_category: Callable[[User, str, CategoryKind], Category]
) -> None:
    for name in ["leisure", "Housing", "food", "Transport"]:
        add_category(stored_ada, name, CategoryKind.EXPENSE)

    categories = CategoryRepository(session).list_by_user(stored_ada.id)

    assert [category.name for category in categories] == ["food", "Housing", "leisure", "Transport"]


def test_list_by_user_keeps_the_same_order_for_two_categories_with_the_same_name(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    # Children of two parents can have the same name.
    first = add_child(add_category(stored_ada, "Food", CategoryKind.EXPENSE), "Other")
    second = add_child(add_category(stored_ada, "Housing", CategoryKind.EXPENSE), "Other")
    repository = CategoryRepository(session)

    in_order = [category for category in repository.list_by_user(stored_ada.id) if category.name == "Other"]

    assert in_order == sorted([first, second], key=lambda category: category.id)


def test_save_all_writes_a_parent_and_its_children_in_one_flush(session: Session, stored_ada: User) -> None:
    food = Category(user_id=stored_ada.id, name="Food", kind=CategoryKind.EXPENSE)
    groceries = Category(user_id=stored_ada.id, parent_id=food.id, name="Groceries", kind=CategoryKind.EXPENSE)
    salary = Category(user_id=stored_ada.id, name="Salary", kind=CategoryKind.INCOME)
    repository = CategoryRepository(session)

    repository.save_all([food, groceries, salary])

    session.expire_all()
    assert repository.list_by_user(stored_ada.id) == [food, groceries, salary]
    assert groceries.top_id == food.id


def test_list_by_user_with_a_kind_gives_only_the_categories_of_that_kind(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    groceries = add_child(food, "Groceries")
    work = add_category(stored_ada, "Work", CategoryKind.INCOME)
    salary = add_child(work, "Salary")
    repository = CategoryRepository(session)

    assert repository.list_by_user(stored_ada.id, CategoryKind.EXPENSE) == [food, groceries]
    assert repository.list_by_user(stored_ada.id, CategoryKind.INCOME) == [salary, work]


def test_get_by_id_and_user_gives_the_category_of_the_person(
    session: Session, stored_ada: User, add_category: Callable[[User, str, CategoryKind], Category]
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)

    assert CategoryRepository(session).get_by_id_and_user(food.id, stored_ada.id) == food


def test_get_by_id_and_user_gives_nothing_for_the_category_of_another_person(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)

    assert CategoryRepository(session).get_by_id_and_user(food.id, stored_grace.id) is None


def test_get_by_id_and_user_gives_nothing_for_an_id_that_no_category_has(session: Session, stored_ada: User) -> None:
    assert CategoryRepository(session).get_by_id_and_user(uuid.uuid4(), stored_ada.id) is None


@pytest.mark.parametrize("name", ["Food", "food", "FOOD"])
def test_get_by_name_finds_a_top_category_and_ignores_the_case_of_the_letters(
    session: Session, stored_ada: User, add_category: Callable[[User, str, CategoryKind], Category], name: str
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    add_category(stored_ada, "Leisure", CategoryKind.EXPENSE)

    assert CategoryRepository(session).get_by_name(stored_ada.id, None, name) == food


def test_get_by_name_finds_a_child_of_the_parent_only(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    housing = add_category(stored_ada, "Housing", CategoryKind.EXPENSE)
    other = add_child(food, "Other")
    repository = CategoryRepository(session)

    assert repository.get_by_name(stored_ada.id, food.id, "other") == other
    # The name is free below a different parent, and at the top.
    assert repository.get_by_name(stored_ada.id, housing.id, "Other") is None
    assert repository.get_by_name(stored_ada.id, None, "Other") is None


def test_get_by_name_does_not_find_the_category_of_another_person(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    add_category(stored_ada, "Food", CategoryKind.EXPENSE)

    assert CategoryRepository(session).get_by_name(stored_grace.id, None, "Food") is None


def test_has_children_tells_if_a_category_is_a_parent(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    leisure = add_category(stored_ada, "Leisure", CategoryKind.EXPENSE)
    groceries = add_child(food, "Groceries")
    repository = CategoryRepository(session)

    assert repository.has_children(food.id) is True
    assert repository.has_children(leisure.id) is False
    assert repository.has_children(groceries.id) is False


def test_get_with_parent_name_gives_a_top_category_with_no_name_of_a_parent(
    session: Session, stored_ada: User, add_category: Callable[[User, str, CategoryKind], Category]
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)

    assert CategoryRepository(session).get_with_parent_name(food.id) == (food, None)


def test_get_with_parent_name_gives_a_child_with_the_name_of_its_parent(
    session: Session,
    stored_ada: User,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    groceries = add_child(add_category(stored_ada, "Food", CategoryKind.EXPENSE), "Groceries")
    add_category(stored_ada, "Leisure", CategoryKind.EXPENSE)

    assert CategoryRepository(session).get_with_parent_name(groceries.id) == (groceries, "Food")


def test_get_with_parent_name_gives_the_category_of_each_person(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    of_ada = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    of_grace = add_category(stored_grace, "Food", CategoryKind.EXPENSE)

    # The search has no owner, so the service must decide who can see the category.
    repository = CategoryRepository(session)
    assert repository.get_with_parent_name(of_ada.id) == (of_ada, None)
    assert repository.get_with_parent_name(of_grace.id) == (of_grace, None)


def test_get_with_parent_name_gives_nothing_for_an_id_that_no_category_has(session: Session) -> None:
    assert CategoryRepository(session).get_with_parent_name(uuid.uuid4()) is None
