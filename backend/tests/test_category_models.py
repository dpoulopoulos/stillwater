import uuid

import pytest
from pydantic import ValidationError

from app.models.category import CategoryCreate, CategoryKind, CategoryUpdate


def messages_of(error: ValidationError) -> list[tuple[tuple[int | str, ...], str]]:
    """Give the field and the message of each problem."""
    return [(problem["loc"], problem["msg"]) for problem in error.errors()]


@pytest.mark.parametrize("kind", CategoryKind)
def test_a_new_category_has_a_name_and_a_kind(kind: CategoryKind) -> None:
    category = CategoryCreate.model_validate({"name": "Food", "kind": kind.value})

    assert (category.name, category.kind) == ("Food", kind)


def test_a_new_category_without_a_parent_is_a_top_category() -> None:
    assert CategoryCreate.model_validate({"name": "Food", "kind": "expense"}).parent_id is None
    assert CategoryCreate.model_validate({"name": "Food", "kind": "expense", "parent_id": None}).parent_id is None


def test_a_new_child_has_the_id_of_its_parent() -> None:
    parent_id = uuid.uuid4()

    child = CategoryCreate.model_validate({"name": "Groceries", "kind": "expense", "parent_id": str(parent_id)})

    assert child.parent_id == parent_id


def test_a_parent_id_that_is_not_a_uuid_is_refused() -> None:
    with pytest.raises(ValidationError) as refusal:
        CategoryCreate.model_validate({"name": "Groceries", "kind": "expense", "parent_id": "1234"})

    assert [problem["loc"] for problem in refusal.value.errors()] == [("parent_id",)]


def test_the_spaces_at_the_two_ends_of_the_name_go_and_the_spaces_inside_stay() -> None:
    category = CategoryCreate.model_validate({"name": " \t Public  transport \n ", "kind": "expense"})

    assert category.name == "Public  transport"


@pytest.mark.parametrize("name", ["", " ", " \t\n "])
def test_an_empty_name_is_refused(name: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        CategoryCreate.model_validate({"name": name, "kind": "expense"})

    assert messages_of(refusal.value) == [(("name",), "String should have at least 1 character")]


def test_a_name_of_100_characters_is_accepted() -> None:
    # The spaces at the two ends do not count.
    category = CategoryCreate.model_validate({"name": f"  {'a' * 100}  ", "kind": "expense"})

    assert category.name == "a" * 100


def test_a_name_of_101_characters_is_refused() -> None:
    with pytest.raises(ValidationError) as refusal:
        CategoryCreate.model_validate({"name": "a" * 101, "kind": "expense"})

    assert messages_of(refusal.value) == [(("name",), "String should have at most 100 characters")]


@pytest.mark.parametrize("kind", ["", "transfer", "Expense", "INCOME"])
def test_a_kind_that_is_not_in_the_list_is_refused(kind: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        CategoryCreate.model_validate({"name": "Food", "kind": kind})

    assert messages_of(refusal.value) == [(("kind",), "Input should be 'expense' or 'income'")]


@pytest.mark.parametrize("field", ["name", "kind"])
def test_the_name_and_the_kind_of_a_new_category_are_necessary(field: str) -> None:
    values = {"name": "Food", "kind": "expense"}
    del values[field]

    with pytest.raises(ValidationError) as refusal:
        CategoryCreate.model_validate(values)

    assert messages_of(refusal.value) == [((field,), "Field required")]


def test_a_change_of_a_category_has_a_name() -> None:
    assert CategoryUpdate.model_validate({"name": "Eating"}).name == "Eating"


def test_the_spaces_at_the_two_ends_of_the_new_name_go() -> None:
    assert CategoryUpdate.model_validate({"name": " \t Eating  out \n "}).name == "Eating  out"


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("", "String should have at least 1 character"),
        ("   ", "String should have at least 1 character"),
        ("a" * 101, "String should have at most 100 characters"),
        (None, "Input should be a valid string"),
    ],
)
def test_a_new_name_has_the_same_rules_as_the_name_of_a_new_category(name: str | None, message: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        CategoryUpdate.model_validate({"name": name})

    assert messages_of(refusal.value) == [(("name",), message)]


def test_a_change_of_a_category_needs_a_name() -> None:
    with pytest.raises(ValidationError) as refusal:
        CategoryUpdate.model_validate({})

    assert messages_of(refusal.value) == [(("name",), "Field required")]


@pytest.mark.parametrize("field", ["kind", "parent_id", "user_id", "id", "created_at", "children"])
def test_a_change_of_a_category_can_change_only_the_name(field: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        CategoryUpdate.model_validate({"name": "Eating", field: "a value"})

    assert messages_of(refusal.value) == [((field,), "Extra inputs are not permitted")]
