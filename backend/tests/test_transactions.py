import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func
from sqlmodel import Session, select

from app.models.account import AccountRole
from app.models.transaction import Transaction

EVERYDAY = {"name": "Everyday", "type": "current", "currency": "EUR"}
LUNCH: dict[str, Any] = {"kind": "expense", "amount": 1250, "date": "2027-01-15"}
NO_ACCOUNT = {"detail": "There is no account with this ID."}
NO_RIGHT = {"detail": "Your role in this account does not permit this action."}
NO_TRANSACTION = {"detail": "The account has no transaction with this ID."}
NOT_OWN_CATEGORY = {"detail": "You have no category with this ID. Use one of your own categories."}
WRONG_KIND = {
    "detail": (
        "The category must have the kind of the transaction: an expense category for an expense, "
        "and an income category for an income."
    )
}
NULL_REFUSED = "A transaction always has this value. To keep the value, do not send the field."
ONLY_A_TRANSFER = {"detail": "Only a transfer has a counter amount."}


def problems_of(response: httpx2.Response) -> list[tuple[list[str], str]]:
    """Give the field and the message of each problem that a 422 answer tells."""
    return [(problem["loc"], problem["msg"]) for problem in response.json()["detail"]]


def count_transactions(session: Session) -> int:
    """Give the number of the transactions in the database. The database of a developer can have some."""
    return session.exec(select(func.count()).select_from(Transaction)).one()


def make_account(browser: TestClient) -> str:
    """Make an account for the signed-in person, and give the path of its transactions."""
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()
    return f"/api/v1/accounts/{account['id']}/transactions"


def make_category(browser: TestClient, name: str, kind: str = "expense", parent_id: str | None = None) -> str:
    """Make a category for the signed-in person, and give its ID."""
    response = browser.post("/api/v1/categories", json={"name": name, "kind": kind, "parent_id": parent_id})
    category_id: str = response.json()["id"]
    return category_id


def test_a_writer_records_an_expense_with_a_category_and_reads_it_back_with_the_name_of_the_category(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    transactions = make_account(browser)
    groceries = make_category(browser, "Groceries", parent_id=make_category(browser, "Nutrition"))

    created = browser.post(transactions, json=LUNCH | {"description": "Market", "category_id": groceries})
    read = browser.get(f"{transactions}/{created.json()['id']}")

    assert (created.status_code, read.status_code) == (201, 200)
    assert read.json() == created.json()
    assert read.json()["category"] == {"id": groceries, "name": "Groceries", "parent_name": "Nutrition"}


def test_a_transaction_in_an_answer_has_only_its_thirteen_fields(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    transactions = make_account(browser)
    me = browser.get("/api/v1/me").json()

    transaction = browser.post(transactions, json=LUNCH | {"description": "Lunch"}).json()

    created_at = datetime.fromisoformat(transaction.pop("created_at"))
    assert datetime.now(UTC) - created_at < timedelta(minutes=1)
    transaction_id = transaction.pop("id")
    assert str(uuid.UUID(transaction_id)) == transaction_id
    assert transaction == {
        "account_id": transactions.split("/")[4],
        "kind": "expense",
        "amount": 1250,
        "currency": "EUR",
        "date": "2027-01-15",
        "description": "Lunch",
        "category": None,
        # Only a transfer has these three values.
        "counter_account_id": None,
        "counter_account_name": None,
        "counter_amount": None,
        "created_by": me["id"],
    }


def test_post_records_an_income_with_an_income_category(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()
    transactions = make_account(browser)
    wages = make_category(browser, "Wages", "income")

    response = browser.post(
        transactions, json={"kind": "income", "amount": 250000, "date": "2027-01-31", "category_id": wages}
    )

    assert response.status_code == 201
    assert (response.json()["kind"], response.json()["category"]["name"]) == ("income", "Wages")
    row = session.exec(select(Transaction).where(Transaction.id == uuid.UUID(response.json()["id"]))).one()
    assert (row.kind, row.amount, str(row.date), str(row.category_id)) == ("income", 250000, "2027-01-31", wages)


def test_the_amount_in_an_answer_is_in_the_currency_of_the_account(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY | {"currency": "JPY"}).json()

    response = browser.post(f"/api/v1/accounts/{account['id']}/transactions", json=LUNCH)

    assert (response.json()["amount"], response.json()["currency"]) == (1250, "JPY")


@pytest.mark.parametrize("role", AccountRole)
def test_a_second_member_reads_the_same_transaction_and_sees_the_name_of_the_category(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    join_as_grace: Callable[[str, AccountRole], None],
    role: AccountRole,
) -> None:
    sign_in()
    transactions = make_account(browser)
    groceries = make_category(browser, "Groceries", parent_id=make_category(browser, "Nutrition"))
    of_ada = browser.post(transactions, json=LUNCH | {"category_id": groceries}).json()

    join_as_grace(of_ada["account_id"], role)
    response = browser.get(f"{transactions}/{of_ada['id']}")

    assert response.status_code == 200
    assert response.json() == of_ada
    assert response.json()["category"] == {"id": groceries, "name": "Groceries", "parent_name": "Nutrition"}
    # The category is not in the list of the second member.
    assert groceries not in browser.get("/api/v1/categories").text


def test_a_member_with_the_writer_role_records_a_transaction_in_their_own_name(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], join_as_grace: Callable[[str, AccountRole], None]
) -> None:
    sign_in()
    transactions = make_account(browser)

    join_as_grace(transactions.split("/")[4], AccountRole.WRITER)
    response = browser.post(transactions, json=LUNCH)

    assert response.status_code == 201
    assert response.json()["created_by"] == browser.get("/api/v1/me").json()["id"]


def test_a_reader_gets_403_for_post_patch_and_delete(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    join_as_grace: Callable[[str, AccountRole], None],
    session: Session,
) -> None:
    sign_in()
    transactions = make_account(browser)
    of_ada = browser.post(transactions, json=LUNCH).json()
    before = count_transactions(session)

    join_as_grace(of_ada["account_id"], AccountRole.READER)
    post = browser.post(transactions, json=LUNCH)
    patch = browser.patch(f"{transactions}/{of_ada['id']}", json={"amount": 1})
    delete = browser.delete(f"{transactions}/{of_ada['id']}")

    assert [response.status_code for response in (post, patch, delete)] == [403, 403, 403]
    assert [response.json() for response in (post, patch, delete)] == [NO_RIGHT, NO_RIGHT, NO_RIGHT]
    assert count_transactions(session) == before
    assert browser.get(f"{transactions}/{of_ada['id']}").json() == of_ada


def test_a_person_who_is_not_a_member_gets_404_for_each_route(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    sign_in_as_grace: Callable[[], None],
    sign_in_as_ada: Callable[[], None],
    session: Session,
) -> None:
    sign_in()
    transactions = make_account(browser)
    of_ada = browser.post(transactions, json=LUNCH).json()
    before = count_transactions(session)

    sign_in_as_grace()
    answers = [
        browser.post(transactions, json=LUNCH),
        browser.get(f"{transactions}/{of_ada['id']}"),
        browser.patch(f"{transactions}/{of_ada['id']}", json={"amount": 1}),
        browser.delete(f"{transactions}/{of_ada['id']}"),
    ]

    assert [response.status_code for response in answers] == [404, 404, 404, 404]
    # The same answer as for an account that does not exist, so a stranger learns nothing.
    assert [response.json() for response in answers] == [NO_ACCOUNT] * 4
    assert count_transactions(session) == before
    sign_in_as_ada()
    assert browser.get(f"{transactions}/{of_ada['id']}").json() == of_ada


def test_each_route_answers_404_for_an_account_that_does_not_exist(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    transactions = f"/api/v1/accounts/{uuid.uuid4()}/transactions"

    answers = [
        browser.post(transactions, json=LUNCH),
        browser.get(f"{transactions}/{uuid.uuid4()}"),
        browser.patch(f"{transactions}/{uuid.uuid4()}", json={"amount": 1}),
        browser.delete(f"{transactions}/{uuid.uuid4()}"),
    ]

    assert [(response.status_code, response.json()) for response in answers] == [(404, NO_ACCOUNT)] * 4


def test_the_routes_of_one_transaction_answer_404_for_a_transaction_that_does_not_exist(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    transactions = make_account(browser)

    answers = [
        browser.get(f"{transactions}/{uuid.uuid4()}"),
        browser.patch(f"{transactions}/{uuid.uuid4()}", json={"amount": 1}),
        browser.delete(f"{transactions}/{uuid.uuid4()}"),
    ]

    assert [(response.status_code, response.json()) for response in answers] == [(404, NO_TRANSACTION)] * 3


def test_the_routes_of_one_transaction_answer_404_for_a_transaction_of_a_different_account(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    transactions = make_account(browser)
    of_a_second_account = make_account(browser)
    lunch = browser.post(transactions, json=LUNCH).json()

    answers = [
        browser.get(f"{of_a_second_account}/{lunch['id']}"),
        browser.patch(f"{of_a_second_account}/{lunch['id']}", json={"amount": 1}),
        browser.delete(f"{of_a_second_account}/{lunch['id']}"),
    ]

    assert [(response.status_code, response.json()) for response in answers] == [(404, NO_TRANSACTION)] * 3
    assert browser.get(f"{transactions}/{lunch['id']}").json() == lunch


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("amount", 0, "Input should be greater than 0"),
        ("amount", -1250, "Input should be greater than 0"),
        ("amount", 12.5, "Input should be a valid integer"),
        ("amount", 12.0, "Input should be a valid integer"),
        ("amount", "1250", "Input should be a valid integer"),
        ("amount", 2**63, "Input should be less than or equal to 9223372036854775807"),
        ("kind", "transfer", "Input should be 'expense' or 'income'"),
        ("kind", "refund", "Input should be 'expense' or 'income'"),
        ("date", 0, "Input should be a valid date in the format YYYY-MM-DD"),
        ("description", "  ", "String should have at least 1 character"),
        ("description", "a" * 201, "String should have at most 200 characters"),
    ],
)
def test_post_answers_422_with_a_clear_message_for_a_wrong_value(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    session: Session,
    field: str,
    value: int | float | str,
    message: str,
) -> None:
    sign_in()
    transactions = make_account(browser)
    before = count_transactions(session)

    response = browser.post(transactions, json=LUNCH | {field: value})

    assert response.status_code == 422
    assert problems_of(response) == [(["body", field], message)]
    assert count_transactions(session) == before


@pytest.mark.parametrize("date", ["15/01/2027", "2027-02-30", "2027-01-15T10:30:00", ""])
def test_post_answers_422_for_a_date_that_is_not_a_day_in_the_iso_format(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], date: str
) -> None:
    sign_in()

    response = browser.post(make_account(browser), json=LUNCH | {"date": date})

    assert response.status_code == 422
    assert [problem["loc"] for problem in response.json()["detail"]] == [["body", "date"]]


@pytest.mark.parametrize("field", ["kind", "amount", "date"])
def test_post_answers_422_when_a_field_is_not_there(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], field: str
) -> None:
    sign_in()
    values = dict(LUNCH)
    del values[field]

    response = browser.post(make_account(browser), json=values)

    assert response.status_code == 422
    assert problems_of(response) == [(["body", field], "Field required")]


def test_post_removes_the_spaces_at_the_two_ends_of_the_description(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.post(make_account(browser), json=LUNCH | {"description": "  Lunch with Grace \n"})

    assert response.json()["description"] == "Lunch with Grace"


def test_post_answers_422_for_a_category_of_a_different_person(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    join_as_grace: Callable[[str, AccountRole], None],
    sign_in_as_ada: Callable[[], None],
    session: Session,
) -> None:
    sign_in()
    transactions = make_account(browser)
    join_as_grace(transactions.split("/")[4], AccountRole.WRITER)
    of_grace = make_category(browser, "Eating")
    sign_in_as_ada()
    before = count_transactions(session)

    response = browser.post(transactions, json=LUNCH | {"category_id": of_grace})

    assert response.status_code == 422
    assert response.json() == NOT_OWN_CATEGORY
    assert count_transactions(session) == before


def test_post_answers_422_for_a_category_that_does_not_exist(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.post(make_account(browser), json=LUNCH | {"category_id": str(uuid.uuid4())})

    # The same answer as for the category of a different person.
    assert response.status_code == 422
    assert response.json() == NOT_OWN_CATEGORY


@pytest.mark.parametrize(("kind", "kind_of_category"), [("expense", "income"), ("income", "expense")])
def test_post_answers_422_for_a_category_with_a_different_kind_than_the_transaction(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session, kind: str, kind_of_category: str
) -> None:
    sign_in()
    transactions = make_account(browser)
    category = make_category(browser, "Refunds", kind_of_category)
    before = count_transactions(session)

    response = browser.post(transactions, json=LUNCH | {"kind": kind, "category_id": category})

    assert response.status_code == 422
    assert response.json() == WRONG_KIND
    assert count_transactions(session) == before


def test_post_answers_422_for_a_category_id_that_is_not_a_uuid(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.post(make_account(browser), json=LUNCH | {"category_id": "1234"})

    assert response.status_code == 422
    assert [problem["loc"] for problem in response.json()["detail"]] == [["body", "category_id"]]


def test_patch_changes_the_amount_the_date_the_description_and_the_category(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    transactions = make_account(browser)
    nutrition, leisure = make_category(browser, "Nutrition"), make_category(browser, "Free time")
    lunch = browser.post(transactions, json=LUNCH | {"description": "Lunch", "category_id": nutrition}).json()
    cinema = {"amount": 990, "date": "2027-01-16", "description": "Cinema"}

    response = browser.patch(f"{transactions}/{lunch['id']}", json=cinema | {"category_id": leisure})

    assert response.status_code == 200
    assert response.json() == lunch | cinema | {"category": {"id": leisure, "name": "Free time", "parent_name": None}}
    assert browser.get(f"{transactions}/{lunch['id']}").json() == response.json()


def test_patch_keeps_a_value_that_the_body_does_not_have(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    transactions = make_account(browser)
    nutrition = make_category(browser, "Nutrition")
    lunch = browser.post(transactions, json=LUNCH | {"description": "Lunch", "category_id": nutrition}).json()

    only_the_amount = browser.patch(f"{transactions}/{lunch['id']}", json={"amount": 990})
    nothing = browser.patch(f"{transactions}/{lunch['id']}", json={})

    assert only_the_amount.json() == lunch | {"amount": 990}
    assert nothing.json() == lunch | {"amount": 990}


def test_patch_with_null_removes_the_description_and_the_category(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    transactions = make_account(browser)
    nutrition = make_category(browser, "Nutrition")
    lunch = browser.post(transactions, json=LUNCH | {"description": "Lunch", "category_id": nutrition}).json()

    response = browser.patch(f"{transactions}/{lunch['id']}", json={"description": None, "category_id": None})

    assert response.status_code == 200
    assert response.json() == lunch | {"description": None, "category": None}
    # The category itself is still there.
    assert nutrition in browser.get("/api/v1/categories").text


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("amount", 0, "Input should be greater than 0"),
        ("amount", 9.9, "Input should be a valid integer"),
        ("amount", None, NULL_REFUSED),
        ("date", None, NULL_REFUSED),
        ("date", 0, "Input should be a valid date in the format YYYY-MM-DD"),
        ("description", "", "String should have at least 1 character"),
        ("description", "a" * 201, "String should have at most 200 characters"),
        ("kind", "income", "Extra inputs are not permitted"),
        ("account_id", str(uuid.uuid4()), "Extra inputs are not permitted"),
        ("counter_account_id", str(uuid.uuid4()), "Extra inputs are not permitted"),
        ("counter_amount", 0, "Input should be greater than 0"),
        ("counter_amount", 10.5, "Input should be a valid integer"),
        ("created_by", str(uuid.uuid4()), "Extra inputs are not permitted"),
        ("currency", "USD", "Extra inputs are not permitted"),
    ],
)
def test_patch_answers_422_with_a_clear_message_for_a_wrong_body(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    field: str,
    value: int | float | str | None,
    message: str,
) -> None:
    sign_in()
    transactions = make_account(browser)
    lunch = browser.post(transactions, json=LUNCH | {"description": "Lunch"}).json()

    # The description is a correct value. A refused body changes nothing, also not its correct values.
    response = browser.patch(f"{transactions}/{lunch['id']}", json={"description": "Dinner"} | {field: value})

    assert response.status_code == 422
    assert problems_of(response) == [(["body", field], message)]
    assert browser.get(f"{transactions}/{lunch['id']}").json() == lunch


def test_patch_answers_422_for_a_category_of_a_different_kind_and_for_one_that_does_not_exist(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    transactions = make_account(browser)
    wages = make_category(browser, "Wages", "income")
    lunch = browser.post(transactions, json=LUNCH).json()

    wrong_kind = browser.patch(f"{transactions}/{lunch['id']}", json={"category_id": wages})
    not_there = browser.patch(f"{transactions}/{lunch['id']}", json={"category_id": str(uuid.uuid4())})

    assert (wrong_kind.status_code, wrong_kind.json()) == (422, WRONG_KIND)
    assert (not_there.status_code, not_there.json()) == (422, NOT_OWN_CATEGORY)
    assert browser.get(f"{transactions}/{lunch['id']}").json() == lunch


def test_patch_answers_422_for_a_counter_amount_of_an_expense_and_accepts_null(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    transactions = make_account(browser)
    lunch = browser.post(transactions, json=LUNCH).json()

    with_a_value = browser.patch(f"{transactions}/{lunch['id']}", json={"amount": 990, "counter_amount": 1070})
    # A form sends each field, also the ones that a transaction of this kind does not have.
    with_null = browser.patch(f"{transactions}/{lunch['id']}", json={"amount": 880, "counter_amount": None})

    assert (with_a_value.status_code, with_a_value.json()) == (422, ONLY_A_TRANSFER)
    assert (with_null.status_code, with_null.json()) == (200, lunch | {"amount": 880})


def test_a_writer_changes_a_transaction_of_a_different_member_and_keeps_its_category(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], join_as_grace: Callable[[str, AccountRole], None]
) -> None:
    sign_in()
    transactions = make_account(browser)
    of_ada = make_category(browser, "Nutrition")
    lunch = browser.post(transactions, json=LUNCH | {"category_id": of_ada}).json()

    join_as_grace(lunch["account_id"], AccountRole.WRITER)
    without_the_field = browser.patch(f"{transactions}/{lunch['id']}", json={"amount": 990})
    # A form sends each field, also the ones that did not change.
    with_the_same_id = browser.patch(f"{transactions}/{lunch['id']}", json={"amount": 880, "category_id": of_ada})

    assert (without_the_field.status_code, with_the_same_id.status_code) == (200, 200)
    assert without_the_field.json() == lunch | {"amount": 990}
    # The person who recorded the transaction does not change.
    assert with_the_same_id.json() == lunch | {"amount": 880}


def test_a_writer_removes_the_category_of_a_different_member_or_sets_one_of_their_own(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], join_as_grace: Callable[[str, AccountRole], None]
) -> None:
    sign_in()
    transactions = make_account(browser)
    of_ada = make_category(browser, "Nutrition")
    other_of_ada = make_category(browser, "Free time")
    lunch = browser.post(transactions, json=LUNCH | {"category_id": of_ada}).json()

    join_as_grace(lunch["account_id"], AccountRole.WRITER)
    of_grace = make_category(browser, "Eating")
    second_of_ada = browser.patch(f"{transactions}/{lunch['id']}", json={"category_id": other_of_ada})
    own = browser.patch(f"{transactions}/{lunch['id']}", json={"category_id": of_grace})
    removed = browser.patch(f"{transactions}/{lunch['id']}", json={"category_id": None})

    # The writer cannot take a second category of the other member.
    assert (second_of_ada.status_code, second_of_ada.json()) == (422, NOT_OWN_CATEGORY)
    assert own.json() == lunch | {"category": {"id": of_grace, "name": "Eating", "parent_name": None}}
    assert removed.json() == lunch | {"category": None}


def test_delete_removes_the_transaction(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()
    transactions = make_account(browser)
    lunch = browser.post(transactions, json=LUNCH).json()
    dinner = browser.post(transactions, json=LUNCH | {"amount": 3000}).json()

    response = browser.delete(f"{transactions}/{lunch['id']}")

    assert response.status_code == 204
    assert response.content == b""
    assert browser.get(f"{transactions}/{lunch['id']}").status_code == 404
    assert session.exec(select(Transaction).where(Transaction.id == uuid.UUID(lunch["id"]))).first() is None
    assert browser.get(f"{transactions}/{dinner['id']}").json() == dinner


def test_a_writer_deletes_a_transaction_of_a_different_member(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], join_as_grace: Callable[[str, AccountRole], None]
) -> None:
    sign_in()
    transactions = make_account(browser)
    lunch = browser.post(transactions, json=LUNCH).json()

    join_as_grace(lunch["account_id"], AccountRole.WRITER)
    response = browser.delete(f"{transactions}/{lunch['id']}")

    assert response.status_code == 204
    assert browser.get(f"{transactions}/{lunch['id']}").json() == NO_TRANSACTION


@pytest.mark.parametrize(
    ("method", "path", "loc"),
    [
        ("POST", "/api/v1/accounts/1234/transactions", ["path", "account_id"]),
        ("GET", f"/api/v1/accounts/1234/transactions/{uuid.uuid4()}", ["path", "account_id"]),
        ("GET", f"/api/v1/accounts/{uuid.uuid4()}/transactions/1234", ["path", "transaction_id"]),
        ("PATCH", f"/api/v1/accounts/{uuid.uuid4()}/transactions/1234", ["path", "transaction_id"]),
        ("DELETE", f"/api/v1/accounts/{uuid.uuid4()}/transactions/1234", ["path", "transaction_id"]),
    ],
)
def test_each_route_answers_422_for_an_id_that_is_not_a_uuid(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], method: str, path: str, loc: list[str]
) -> None:
    sign_in()

    response = browser.request(method, path, json=None if method in ("GET", "DELETE") else LUNCH | {"kind": None})

    assert response.status_code == 422
    assert loc in [problem["loc"] for problem in response.json()["detail"]]


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", f"/api/v1/accounts/{uuid.uuid4()}/transactions", LUNCH),
        ("GET", f"/api/v1/accounts/{uuid.uuid4()}/transactions/{uuid.uuid4()}", None),
        ("PATCH", f"/api/v1/accounts/{uuid.uuid4()}/transactions/{uuid.uuid4()}", {"amount": 990}),
        ("DELETE", f"/api/v1/accounts/{uuid.uuid4()}/transactions/{uuid.uuid4()}", None),
    ],
)
def test_each_route_answers_401_when_nobody_is_signed_in(
    browser: TestClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    response = browser.request(method, path, json=body)

    assert response.status_code == 401


def test_the_routes_answer_401_after_the_sign_out(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    sign_in()
    transactions = make_account(browser)
    lunch = browser.post(transactions, json=LUNCH).json()

    browser.post("/api/auth/google/logout")

    assert browser.post(transactions, json=LUNCH).status_code == 401
    assert browser.get(f"{transactions}/{lunch['id']}").status_code == 401
    assert browser.patch(f"{transactions}/{lunch['id']}", json={"amount": 990}).status_code == 401
    assert browser.delete(f"{transactions}/{lunch['id']}").status_code == 401
