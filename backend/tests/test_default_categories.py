import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlmodel import Session

from app.default_categories import (
    DEFAULT_CATEGORIES,
    DEFAULT_CATEGORIES_FILE,
    DefaultCategory,
    default_categories,
    load_default_categories,
)
from app.models.category import Category, CategoryKind
from app.models.user import User
from app.repositories.category import CategoryRepository


def tree_of(categories: list[Category]) -> dict[tuple[str, CategoryKind], set[str]]:
    """Give the name and the kind of each top category, with the names of its children."""
    tops = {category.id: category for category in categories if category.parent_id is None}
    tree: dict[tuple[str, CategoryKind], set[str]] = {(top.name, top.kind): set() for top in tops.values()}
    for category in categories:
        if category.parent_id is not None:
            parent = tops[category.parent_id]
            tree[(parent.name, parent.kind)].add(category.name)
    return tree


def test_the_file_gives_the_top_categories_of_each_kind_with_their_children(
    write_default_set: Callable[[str], Path],
) -> None:
    path = write_default_set(
        "expense:\n"
        "  - name: Food & Drink\n"
        "    children:\n"
        "      - Groceries\n"
        "      - Restaurants\n"
        "  - name: Other\n"
        "income:\n"
        "  - name: Salary\n"
    )

    loaded = load_default_categories(path)

    assert loaded.expense == (
        DefaultCategory(name="Food & Drink", children=("Groceries", "Restaurants")),
        DefaultCategory(name="Other"),
    )
    assert loaded.income == (DefaultCategory(name="Salary"),)


@pytest.mark.parametrize("text", ["", "# Only a comment.\n", "{}\n", "expense: []\nincome: []\n"])
def test_a_file_with_no_categories_is_an_empty_set(write_default_set: Callable[[str], Path], text: str) -> None:
    loaded = load_default_categories(write_default_set(text))

    assert (loaded.expense, loaded.income) == ((), ())


def test_a_file_can_have_one_kind_only(write_default_set: Callable[[str], Path]) -> None:
    loaded = load_default_categories(write_default_set("income:\n  - name: Salary\n"))

    assert (loaded.expense, loaded.income) == ((), (DefaultCategory(name="Salary"),))


def test_the_spaces_at_the_two_ends_of_a_name_go(write_default_set: Callable[[str], Path]) -> None:
    loaded = load_default_categories(write_default_set('expense:\n  - name: " Food "\n    children: [" Groceries "]\n'))

    assert loaded.expense == (DefaultCategory(name="Food", children=("Groceries",)),)


def test_two_top_categories_can_have_a_child_with_the_same_name(write_default_set: Callable[[str], Path]) -> None:
    loaded = load_default_categories(
        write_default_set(
            "expense:\n  - name: Home\n    children: [Insurance]\n  - name: Car\n    children: [Insurance]\n"
        )
    )

    assert [top.children for top in loaded.expense] == [("Insurance",), ("Insurance",)]


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        # Not YAML.
        ("expense: [\n", "cannot read"),
        # A list, and not the two kinds.
        ("- name: Food\n", "must have the keys"),
        # A kind that the app does not have.
        ("expenses:\n  - name: Food\n", "expenses"),
        # A field that a category does not have.
        ("expense:\n  - name: Food\n    kids: [Groceries]\n", "expense.0.kids"),
        ("expense:\n  - children: [Groceries]\n", "expense.0.name"),
        ('expense:\n  - name: ""\n', "expense.0.name"),
        ('expense:\n  - name: "   "\n', "expense.0.name"),
        (f"expense:\n  - name: {'F' * 101}\n", "expense.0.name"),
        (f"income:\n  - name: Salary\n    children: [{'B' * 101}]\n", "income.0.children.0"),
        # YAML reads these as a number and as a truth value, and not as a text.
        ("expense:\n  - name: 2027\n", "expense.0.name"),
        ("expense:\n  - name: Food\n    children: [yes]\n", "expense.0.children.0"),
        # A child has no children.
        ("expense:\n  - name: Food\n    children:\n      - name: Groceries\n", "expense.0.children.0"),
        ("expense:\n  - name: Food\n  - name: food\n", "two top categories with the name `food`"),
        # The kind makes no difference.
        ("expense:\n  - name: Other\nincome:\n  - name: OTHER\n", "two top categories with the name `OTHER`"),
        ("expense:\n  - name: Food\n    children: [Cafes, cafes]\n", "two children with the name `cafes`"),
    ],
)
def test_a_file_that_breaks_a_rule_is_refused(
    write_default_set: Callable[[str], Path], text: str, problem: str
) -> None:
    path = write_default_set(text)

    with pytest.raises(ValueError) as refusal:
        load_default_categories(path)

    # The message tells which file has the problem, and what the problem is.
    assert str(path) in str(refusal.value)
    assert problem in str(refusal.value)


def test_a_file_that_is_not_there_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "no_such_file.yaml"

    with pytest.raises(ValueError, match="no_such_file.yaml"):
        load_default_categories(path)


def test_the_app_has_the_default_set_of_its_file() -> None:
    assert DEFAULT_CATEGORIES == load_default_categories(DEFAULT_CATEGORIES_FILE)
    # The file that comes with the app has categories of the two kinds.
    assert DEFAULT_CATEGORIES.expense
    assert DEFAULT_CATEGORIES.income


@pytest.mark.usefixtures("small_default_set")
def test_the_categories_of_a_person_are_the_default_set(user_id: uuid.UUID) -> None:
    assert tree_of(default_categories(user_id)) == {
        ("Food", CategoryKind.EXPENSE): {"Groceries", "Restaurants"},
        ("Other", CategoryKind.EXPENSE): set(),
        ("Salary", CategoryKind.INCOME): set(),
    }


@pytest.mark.usefixtures("small_default_set")
def test_each_category_of_the_default_set_belongs_to_the_person(user_id: uuid.UUID) -> None:
    categories = default_categories(user_id)

    assert len(categories) == 5
    assert {category.user_id for category in categories} == {user_id}


def test_each_child_of_the_default_set_has_the_kind_of_its_parent(user_id: uuid.UUID) -> None:
    categories = default_categories(user_id)
    kinds = {category.id: category.kind for category in categories}

    children = [category for category in categories if category.parent_id is not None]

    assert children
    assert all(child.kind == kinds[child.parent_id] for child in children if child.parent_id is not None)


def test_each_parent_of_the_default_set_comes_before_its_children(user_id: uuid.UUID) -> None:
    seen: set[uuid.UUID] = set()

    for category in default_categories(user_id):
        # The database gets the rows in this order, and it refuses a child with no parent.
        assert category.parent_id is None or category.parent_id in seen
        seen.add(category.id)


def test_two_sets_do_not_have_the_same_rows(user_id: uuid.UUID) -> None:
    first = {category.id for category in default_categories(user_id)}
    second = {category.id for category in default_categories(user_id)}

    assert first.isdisjoint(second)


def test_the_database_accepts_the_default_set(session: Session, stored_ada: User) -> None:
    repository = CategoryRepository(session)

    saved = repository.save_all(default_categories(stored_ada.id))

    session.expire_all()
    assert tree_of(repository.list_by_user(stored_ada.id)) == tree_of(saved)
    assert len(repository.list_by_user(stored_ada.id)) == len(saved)


def test_the_database_accepts_the_default_set_for_two_people(
    session: Session, stored_ada: User, stored_grace: User
) -> None:
    repository = CategoryRepository(session)

    of_ada = repository.save_all(default_categories(stored_ada.id))
    of_grace = repository.save_all(default_categories(stored_grace.id))

    assert len(repository.list_by_user(stored_ada.id)) == len(of_ada)
    assert len(repository.list_by_user(stored_grace.id)) == len(of_grace)
