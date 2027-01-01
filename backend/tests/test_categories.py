import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func
from sqlmodel import Session, select

from app.models.category import Category

LEISURE = {"name": "Leisure", "kind": "expense"}
NOT_FOUND = {"detail": "There is no category with this ID."}
NO_PARENT = {"detail": "There is no category with the ID of the parent."}
NAME_TAKEN = {"detail": "A category with this name is already there. Give a different name."}
HAS_CHILDREN = {"detail": "This category has children. Delete its children first."}


def problems_of(response: httpx2.Response) -> list[tuple[list[str], str]]:
    """Give the field and the message of each problem that a 422 answer tells."""
    return [(problem["loc"], problem["msg"]) for problem in response.json()["detail"]]


def count_categories(session: Session) -> int:
    """Give the number of the categories in the database. The database of a developer can have some."""
    return session.exec(select(func.count()).select_from(Category)).one()


def names_in(tree: list[dict[str, Any]]) -> list[tuple[str, list[str]]]:
    """Give the name of each top category of a list answer, with the names of its children."""
    return [(top["name"], [child["name"] for child in top["children"]]) for top in tree]


def top_with_name(browser: TestClient, name: str) -> dict[str, Any]:
    """Give the top category of the signed-in person with the name, as the list gives it."""
    tree: list[dict[str, Any]] = browser.get("/api/v1/categories").json()
    (top,) = [top for top in tree if top["name"] == name]
    return top


@pytest.mark.usefixtures("small_default_set")
def test_the_list_of_a_new_person_has_the_default_set_as_a_tree(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.get("/api/v1/categories")

    assert response.status_code == 200
    assert names_in(response.json()) == [("Food", ["Groceries", "Restaurants"]), ("Other", []), ("Salary", [])]
    assert [top["kind"] for top in response.json()] == ["expense", "expense", "income"]


@pytest.mark.usefixtures("small_default_set")
def test_a_category_in_the_list_has_only_its_fields(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    food = browser.get("/api/v1/categories").json()[0]

    groceries, restaurants = food.pop("children")
    for category in (food, groceries, restaurants):
        created_at = datetime.fromisoformat(category.pop("created_at"))
        assert datetime.now(UTC) - created_at < timedelta(minutes=1)
    food_id = food.pop("id")
    assert str(uuid.UUID(food_id)) == food_id
    assert food == {"name": "Food", "kind": "expense", "parent_id": None}
    assert str(uuid.UUID(groceries.pop("id"))) != food_id
    assert groceries == {"name": "Groceries", "kind": "expense", "parent_id": food_id}


@pytest.mark.usefixtures("small_default_set")
@pytest.mark.parametrize(
    ("kind", "names"),
    [
        ("expense", [("Food", ["Groceries", "Restaurants"]), ("Other", [])]),
        ("income", [("Salary", [])]),
    ],
)
def test_the_list_with_a_kind_has_only_the_categories_of_that_kind(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], kind: str, names: list[tuple[str, list[str]]]
) -> None:
    sign_in()

    response = browser.get("/api/v1/categories", params={"kind": kind})

    assert response.status_code == 200
    assert names_in(response.json()) == names


def test_the_list_answers_422_for_a_kind_that_is_not_in_the_list(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.get("/api/v1/categories", params={"kind": "transfer"})

    assert response.status_code == 422
    assert problems_of(response) == [(["query", "kind"], "Input should be 'expense' or 'income'")]


@pytest.mark.usefixtures("small_default_set")
def test_post_makes_a_top_category_and_a_child_and_the_list_shows_them(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()

    top = browser.post("/api/v1/categories", json=LEISURE)
    child = browser.post(
        "/api/v1/categories", json={"name": "Cinema", "kind": "expense", "parent_id": top.json()["id"]}
    )

    assert (top.status_code, child.status_code) == (201, 201)
    assert names_in(browser.get("/api/v1/categories").json()) == [
        ("Food", ["Groceries", "Restaurants"]),
        ("Leisure", ["Cinema"]),
        ("Other", []),
        ("Salary", []),
    ]
    row = session.exec(select(Category).where(Category.id == uuid.UUID(child.json()["id"]))).one()
    assert (row.name, row.kind, str(row.parent_id)) == ("Cinema", "expense", top.json()["id"])


def test_a_category_in_the_answer_of_a_post_has_only_its_five_fields(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    category = browser.post("/api/v1/categories", json=LEISURE).json()

    created_at = datetime.fromisoformat(category.pop("created_at"))
    assert datetime.now(UTC) - created_at < timedelta(minutes=1)
    category_id = category.pop("id")
    assert str(uuid.UUID(category_id)) == category_id
    assert category == {"name": "Leisure", "kind": "expense", "parent_id": None}
    assert top_with_name(browser, "Leisure")["id"] == category_id


def test_the_first_request_of_a_new_person_can_be_the_post(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    # No request before this one made the row of the user.
    response = browser.post("/api/v1/categories", json={"name": "Pets", "kind": "expense"})

    assert response.status_code == 201


def test_post_removes_the_spaces_at_the_two_ends_of_the_name(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.post("/api/v1/categories", json=LEISURE | {"name": "  Free time \n"})

    assert response.json()["name"] == "Free time"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", "", "String should have at least 1 character"),
        ("name", "   ", "String should have at least 1 character"),
        ("name", "a" * 101, "String should have at most 100 characters"),
        ("kind", "transfer", "Input should be 'expense' or 'income'"),
    ],
)
def test_post_answers_422_with_a_clear_message_for_a_wrong_value(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session, field: str, value: str, message: str
) -> None:
    sign_in()
    browser.get("/api/v1/me")
    before = count_categories(session)

    response = browser.post("/api/v1/categories", json=LEISURE | {field: value})

    assert response.status_code == 422
    assert problems_of(response) == [(["body", field], message)]
    assert count_categories(session) == before


@pytest.mark.parametrize("field", ["name", "kind"])
def test_post_answers_422_when_a_field_is_not_there(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], field: str
) -> None:
    sign_in()
    values = dict(LEISURE)
    del values[field]

    response = browser.post("/api/v1/categories", json=values)

    assert response.status_code == 422
    assert problems_of(response) == [(["body", field], "Field required")]


def test_post_answers_422_for_a_parent_id_that_is_not_a_uuid(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.post("/api/v1/categories", json=LEISURE | {"parent_id": "1234"})

    assert response.status_code == 422
    assert [problem["loc"] for problem in response.json()["detail"]] == [["body", "parent_id"]]


@pytest.mark.usefixtures("small_default_set")
def test_post_answers_422_for_a_child_with_a_different_kind_than_its_parent(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()
    food = top_with_name(browser, "Food")
    before = count_categories(session)

    response = browser.post("/api/v1/categories", json={"name": "Refunds", "kind": "income", "parent_id": food["id"]})

    assert response.status_code == 422
    assert response.json() == {"detail": "A child must have the kind of its parent."}
    assert count_categories(session) == before


@pytest.mark.usefixtures("small_default_set")
def test_post_answers_422_for_a_parent_that_is_a_child(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()
    groceries = top_with_name(browser, "Food")["children"][0]
    before = count_categories(session)

    response = browser.post(
        "/api/v1/categories", json={"name": "Fruit", "kind": "expense", "parent_id": groceries["id"]}
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "The parent is a child of a different category. A child cannot be a parent."}
    assert count_categories(session) == before


@pytest.mark.usefixtures("small_default_set")
@pytest.mark.parametrize("name", ["Other", "other", "  OTHER "])
def test_a_second_top_category_with_the_same_name_answers_409(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session, name: str
) -> None:
    sign_in()
    browser.get("/api/v1/me")
    before = count_categories(session)

    # The kind makes no difference.
    response = browser.post("/api/v1/categories", json={"name": name, "kind": "income"})

    assert response.status_code == 409
    assert response.json() == NAME_TAKEN
    assert count_categories(session) == before


@pytest.mark.usefixtures("small_default_set")
def test_a_second_child_with_the_same_name_and_the_same_parent_answers_409(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    food = top_with_name(browser, "Food")

    response = browser.post(
        "/api/v1/categories", json={"name": "groceries", "kind": "expense", "parent_id": food["id"]}
    )

    assert response.status_code == 409
    assert response.json() == NAME_TAKEN
    assert top_with_name(browser, "Food") == food


@pytest.mark.usefixtures("small_default_set")
def test_a_child_can_have_the_name_of_a_child_of_a_different_parent(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    other = top_with_name(browser, "Other")

    response = browser.post(
        "/api/v1/categories", json={"name": "Groceries", "kind": "expense", "parent_id": other["id"]}
    )

    assert response.status_code == 201
    assert names_in(browser.get("/api/v1/categories", params={"kind": "expense"}).json()) == [
        ("Food", ["Groceries", "Restaurants"]),
        ("Other", ["Groceries"]),
    ]


def test_post_answers_404_for_a_parent_that_does_not_exist(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.post("/api/v1/categories", json=LEISURE | {"parent_id": str(uuid.uuid4())})

    assert response.status_code == 404
    assert response.json() == NO_PARENT


@pytest.mark.usefixtures("small_default_set")
def test_post_answers_404_for_a_parent_of_a_different_person(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], sign_in_as_grace: Callable[[], None], session: Session
) -> None:
    sign_in()
    of_ada = top_with_name(browser, "Food")

    sign_in_as_grace()
    browser.get("/api/v1/me")
    before = count_categories(session)
    response = browser.post("/api/v1/categories", json={"name": "Snacks", "kind": "expense", "parent_id": of_ada["id"]})

    # The same answer as for a parent that does not exist, so a stranger learns nothing.
    assert response.status_code == 404
    assert response.json() == NO_PARENT
    assert count_categories(session) == before


@pytest.mark.usefixtures("small_default_set")
def test_the_list_of_a_second_person_does_not_show_the_categories_of_the_first(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], sign_in_as_grace: Callable[[], None]
) -> None:
    sign_in()
    browser.post("/api/v1/categories", json=LEISURE)
    of_ada = {top["id"] for top in browser.get("/api/v1/categories").json()}

    sign_in_as_grace()
    of_grace = browser.get("/api/v1/categories").json()

    # The second person has a default set of their own.
    assert names_in(of_grace) == [("Food", ["Groceries", "Restaurants"]), ("Other", []), ("Salary", [])]
    assert of_ada.isdisjoint(top["id"] for top in of_grace)


@pytest.mark.usefixtures("small_default_set")
def test_patch_changes_the_name(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    sign_in()
    groceries = top_with_name(browser, "Food")["children"][0]

    response = browser.patch(f"/api/v1/categories/{groceries['id']}", json={"name": "  Supermarket "})

    assert response.status_code == 200
    assert response.json() == groceries | {"name": "Supermarket"}
    assert names_in(browser.get("/api/v1/categories").json())[0] == ("Food", ["Restaurants", "Supermarket"])


@pytest.mark.usefixtures("small_default_set")
def test_patch_can_change_only_the_case_of_the_letters(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    food = top_with_name(browser, "Food")

    response = browser.patch(f"/api/v1/categories/{food['id']}", json={"name": "FOOD"})

    assert response.status_code == 200
    assert response.json()["name"] == "FOOD"


@pytest.mark.usefixtures("small_default_set")
@pytest.mark.parametrize("name", ["Other", "other"])
def test_patch_to_the_name_of_a_sibling_answers_409(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], name: str
) -> None:
    sign_in()
    before = browser.get("/api/v1/categories").json()

    response = browser.patch(f"/api/v1/categories/{before[0]['id']}", json={"name": name})

    assert response.status_code == 409
    assert response.json() == NAME_TAKEN
    assert browser.get("/api/v1/categories").json() == before


@pytest.mark.usefixtures("small_default_set")
@pytest.mark.parametrize(
    ("body", "problems"),
    [
        ({"name": ""}, [(["body", "name"], "String should have at least 1 character")]),
        ({"name": "a" * 101}, [(["body", "name"], "String should have at most 100 characters")]),
        ({"name": None}, [(["body", "name"], "Input should be a valid string")]),
        ({}, [(["body", "name"], "Field required")]),
        ({"name": "Eating", "kind": "income"}, [(["body", "kind"], "Extra inputs are not permitted")]),
        ({"name": "Eating", "parent_id": None}, [(["body", "parent_id"], "Extra inputs are not permitted")]),
        ({"name": "Eating", "user_id": "1234"}, [(["body", "user_id"], "Extra inputs are not permitted")]),
    ],
)
def test_patch_answers_422_with_a_clear_message_for_a_wrong_body(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    body: dict[str, str | None],
    problems: list[tuple[list[str], str]],
) -> None:
    sign_in()
    before = browser.get("/api/v1/categories").json()

    response = browser.patch(f"/api/v1/categories/{before[0]['id']}", json=body)

    assert response.status_code == 422
    assert problems_of(response) == problems
    # The name in the same body does not change too.
    assert browser.get("/api/v1/categories").json() == before


@pytest.mark.usefixtures("small_default_set")
def test_delete_removes_a_category_with_no_children(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    food = top_with_name(browser, "Food")

    child = browser.delete(f"/api/v1/categories/{food['children'][0]['id']}")
    top = browser.delete(f"/api/v1/categories/{top_with_name(browser, 'Other')['id']}")

    assert (child.status_code, child.content) == (204, b"")
    assert (top.status_code, top.content) == (204, b"")
    assert names_in(browser.get("/api/v1/categories").json()) == [("Food", ["Restaurants"]), ("Salary", [])]


@pytest.mark.usefixtures("small_default_set")
def test_delete_of_a_category_with_children_answers_409(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    food = top_with_name(browser, "Food")

    response = browser.delete(f"/api/v1/categories/{food['id']}")

    assert response.status_code == 409
    assert response.json() == HAS_CHILDREN
    assert top_with_name(browser, "Food") == food


@pytest.mark.usefixtures("small_default_set")
def test_after_the_delete_of_its_children_a_category_can_go(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    food = top_with_name(browser, "Food")

    for child in food["children"]:
        browser.delete(f"/api/v1/categories/{child['id']}")
    response = browser.delete(f"/api/v1/categories/{food['id']}")

    assert response.status_code == 204
    assert names_in(browser.get("/api/v1/categories").json()) == [("Other", []), ("Salary", [])]


@pytest.mark.usefixtures("small_default_set")
def test_patch_and_delete_of_a_category_of_a_different_person_answer_404(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    sign_in_as_grace: Callable[[], None],
    sign_in_as_ada: Callable[[], None],
) -> None:
    sign_in()
    of_ada = browser.get("/api/v1/categories").json()
    other = top_with_name(browser, "Other")

    sign_in_as_grace()
    patch = browser.patch(f"/api/v1/categories/{other['id']}", json={"name": "Taken"})
    delete = browser.delete(f"/api/v1/categories/{other['id']}")

    assert (patch.status_code, patch.json()) == (404, NOT_FOUND)
    assert (delete.status_code, delete.json()) == (404, NOT_FOUND)
    sign_in_as_ada()
    assert browser.get("/api/v1/categories").json() == of_ada


def test_patch_and_delete_answer_404_for_a_category_that_does_not_exist(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    category = browser.post("/api/v1/categories", json={"name": "Pets", "kind": "expense"}).json()
    browser.delete(f"/api/v1/categories/{category['id']}")

    # A category that is deleted, and an ID that no category had. The answer is the same as for the
    # category of another person, so a stranger learns nothing.
    for category_id in (category["id"], uuid.uuid4()):
        patch = browser.patch(f"/api/v1/categories/{category_id}", json={"name": "Animals"})
        delete = browser.delete(f"/api/v1/categories/{category_id}")
        assert (patch.status_code, patch.json()) == (404, NOT_FOUND)
        assert (delete.status_code, delete.json()) == (404, NOT_FOUND)


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
def test_patch_and_delete_answer_422_for_an_id_that_is_not_a_uuid(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], method: str
) -> None:
    sign_in()

    response = browser.request(
        method, "/api/v1/categories/1234", json={"name": "Eating"} if method == "PATCH" else None
    )

    assert response.status_code == 422
    assert [problem["loc"] for problem in response.json()["detail"]] == [["path", "category_id"]]


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/v1/categories", None),
        ("POST", "/api/v1/categories", LEISURE),
        ("PATCH", f"/api/v1/categories/{uuid.uuid4()}", {"name": "Eating"}),
        ("DELETE", f"/api/v1/categories/{uuid.uuid4()}", None),
    ],
)
def test_each_route_answers_401_when_nobody_is_signed_in(
    browser: TestClient, session: Session, method: str, path: str, body: dict[str, str] | None
) -> None:
    before = count_categories(session)

    response = browser.request(method, path, json=body)

    assert response.status_code == 401
    assert count_categories(session) == before


def test_the_routes_answer_401_after_the_sign_out(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    sign_in()
    category = browser.post("/api/v1/categories", json={"name": "Pets", "kind": "expense"}).json()

    browser.post("/api/auth/google/logout")

    assert browser.get("/api/v1/categories").status_code == 401
    assert browser.post("/api/v1/categories", json=LEISURE).status_code == 401
    assert browser.patch(f"/api/v1/categories/{category['id']}", json={"name": "Animals"}).status_code == 401
    assert browser.delete(f"/api/v1/categories/{category['id']}").status_code == 401
