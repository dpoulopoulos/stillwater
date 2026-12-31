from collections.abc import Callable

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
