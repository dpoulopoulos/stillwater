import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func
from sqlmodel import Session, select

from app.models.account import Account, AccountMember, AccountRole
from app.models.user import User

EVERYDAY = {"name": "Everyday", "type": "current", "currency": "EUR"}
NOT_FOUND = {"detail": "There is no account with this ID."}


def problems_of(response: httpx2.Response) -> list[tuple[list[str], str]]:
    """Give the field and the message of each problem that a 422 answer tells."""
    return [(problem["loc"], problem["msg"]) for problem in response.json()["detail"]]


def count_accounts(session: Session) -> int:
    """Give the number of the accounts in the database. The database of a developer can have some."""
    return session.exec(select(func.count()).select_from(Account)).one()


def test_post_makes_an_account(browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session) -> None:
    sign_in()

    response = browser.post("/api/v1/accounts", json=EVERYDAY)

    assert response.status_code == 201
    account = response.json()
    row = session.exec(select(Account).where(Account.id == uuid.UUID(account["id"]))).one()
    assert (row.name, row.type, row.currency) == ("Everyday", "current", "EUR")


def test_an_account_in_an_answer_has_only_its_six_fields(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    created_at = datetime.fromisoformat(account.pop("created_at"))
    assert datetime.now(UTC) - created_at < timedelta(minutes=1)
    account_id = account.pop("id")
    assert str(uuid.UUID(account_id)) == account_id
    assert account == {"name": "Everyday", "type": "current", "currency": "EUR", "role": "owner"}


def test_after_the_post_the_person_is_the_owner_of_the_account(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()
    me = browser.get("/api/v1/me").json()

    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    member = session.exec(select(AccountMember).where(AccountMember.account_id == uuid.UUID(account["id"]))).one()
    assert (str(member.user_id), member.role) == (me["id"], AccountRole.OWNER)
    assert browser.get(f"/api/v1/accounts/{account['id']}").json()["role"] == "owner"


def test_the_first_request_of_a_new_person_can_be_the_post(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()

    # No request before this one made the row of the user.
    response = browser.post("/api/v1/accounts", json=EVERYDAY)

    assert response.status_code == 201
    assert len(session.exec(select(User).where(User.email == "ada@example.com")).all()) == 1


def test_post_removes_the_spaces_at_the_two_ends_of_the_name(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.post("/api/v1/accounts", json=EVERYDAY | {"name": "  Rainy day \n"})

    assert response.json()["name"] == "Rainy day"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", "", "String should have at least 1 character"),
        ("name", "   ", "String should have at least 1 character"),
        ("name", "a" * 101, "String should have at most 100 characters"),
        ("type", "loan", "Input should be 'cash', 'current', 'savings' or 'credit_card'"),
        ("currency", "eur", "The currency must be an ISO 4217 code in capital letters, for example EUR."),
        ("currency", "ABC", "The currency must be an ISO 4217 code in capital letters, for example EUR."),
        ("currency", "XAU", "The currency must be an ISO 4217 code in capital letters, for example EUR."),
    ],
)
def test_post_answers_422_with_a_clear_message_for_a_wrong_value(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session, field: str, value: str, message: str
) -> None:
    sign_in()
    before = count_accounts(session)

    response = browser.post("/api/v1/accounts", json=EVERYDAY | {field: value})

    assert response.status_code == 422
    assert problems_of(response) == [(["body", field], message)]
    assert count_accounts(session) == before


@pytest.mark.parametrize("field", ["name", "type", "currency"])
def test_post_answers_422_when_a_field_is_not_there(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], field: str
) -> None:
    sign_in()
    values = dict(EVERYDAY)
    del values[field]

    response = browser.post("/api/v1/accounts", json=values)

    assert response.status_code == 422
    assert problems_of(response) == [(["body", field], "Field required")]


def test_the_list_has_the_accounts_of_the_person_in_the_order_of_the_names(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    made = {name: browser.post("/api/v1/accounts", json=EVERYDAY | {"name": name}).json() for name in ["b", "C", "a"]}

    response = browser.get("/api/v1/accounts")

    assert response.status_code == 200
    assert response.json() == [made["a"], made["b"], made["C"]]


def test_the_list_of_a_person_with_no_accounts_is_empty(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.get("/api/v1/accounts")

    assert response.status_code == 200
    assert response.json() == []


def test_the_list_of_a_second_person_does_not_show_the_account(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], sign_in_as_grace: Callable[[], None]
) -> None:
    sign_in()
    browser.post("/api/v1/accounts", json=EVERYDAY)

    sign_in_as_grace()
    of_grace = browser.post("/api/v1/accounts", json=EVERYDAY | {"name": "Of Grace"}).json()

    assert browser.get("/api/v1/accounts").json() == [of_grace]


def test_get_gives_the_account_of_the_person(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    response = browser.get(f"/api/v1/accounts/{account['id']}")

    assert response.status_code == 200
    assert response.json() == account


def test_get_of_a_second_person_answers_404(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], sign_in_as_grace: Callable[[], None]
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    sign_in_as_grace()
    response = browser.get(f"/api/v1/accounts/{account['id']}")

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_get_answers_404_for_an_account_that_does_not_exist(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.get(f"/api/v1/accounts/{uuid.uuid4()}")

    # The same answer as for the account of another person, so a stranger learns nothing.
    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_get_answers_422_for_an_id_that_is_not_a_uuid(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.get("/api/v1/accounts/1234")

    assert response.status_code == 422
    assert [problem["loc"] for problem in response.json()["detail"]] == [["path", "account_id"]]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/v1/accounts"),
        ("GET", "/api/v1/accounts"),
        ("GET", f"/api/v1/accounts/{uuid.uuid4()}"),
    ],
)
def test_each_route_answers_401_when_nobody_is_signed_in(
    browser: TestClient, session: Session, method: str, path: str
) -> None:
    before = count_accounts(session)

    response = browser.request(method, path, json=EVERYDAY if method == "POST" else None)

    assert response.status_code == 401
    assert count_accounts(session) == before


def test_the_routes_answer_401_after_the_sign_out(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    browser.post("/api/auth/google/logout")

    assert browser.get(f"/api/v1/accounts/{account['id']}").status_code == 401
    assert browser.get("/api/v1/accounts").status_code == 401
