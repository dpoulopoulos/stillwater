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
NO_RIGHT = {"detail": "Your role in this account does not permit this action."}
GRACE_AS_READER = {"email": "grace@example.com", "role": "reader"}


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
    ("method", "path", "body"),
    [
        ("POST", "/api/v1/accounts", EVERYDAY),
        ("GET", "/api/v1/accounts", None),
        ("GET", f"/api/v1/accounts/{uuid.uuid4()}", None),
        ("PATCH", f"/api/v1/accounts/{uuid.uuid4()}", {"name": "Rainy day"}),
        ("DELETE", f"/api/v1/accounts/{uuid.uuid4()}", None),
        ("GET", f"/api/v1/accounts/{uuid.uuid4()}/members", None),
        ("POST", f"/api/v1/accounts/{uuid.uuid4()}/members", GRACE_AS_READER),
    ],
)
def test_each_route_answers_401_when_nobody_is_signed_in(
    browser: TestClient, session: Session, method: str, path: str, body: dict[str, str] | None
) -> None:
    before = count_accounts(session)

    response = browser.request(method, path, json=body)

    assert response.status_code == 401
    assert count_accounts(session) == before


def test_the_routes_answer_401_after_the_sign_out(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    browser.post("/api/auth/google/logout")

    assert browser.get(f"/api/v1/accounts/{account['id']}").status_code == 401
    assert browser.get("/api/v1/accounts").status_code == 401
    assert browser.patch(f"/api/v1/accounts/{account['id']}", json={"name": "Rainy day"}).status_code == 401
    assert browser.delete(f"/api/v1/accounts/{account['id']}").status_code == 401
    assert browser.get(f"/api/v1/accounts/{account['id']}/members").status_code == 401
    assert browser.post(f"/api/v1/accounts/{account['id']}/members", json=GRACE_AS_READER).status_code == 401


def test_patch_changes_the_name_and_the_type(browser: TestClient, sign_in: Callable[[], httpx2.Response]) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    response = browser.patch(f"/api/v1/accounts/{account['id']}", json={"name": "Rainy day", "type": "savings"})

    assert response.status_code == 200
    assert response.json() == account | {"name": "Rainy day", "type": "savings"}
    assert browser.get(f"/api/v1/accounts/{account['id']}").json() == response.json()


@pytest.mark.parametrize(
    ("change", "name", "account_type"),
    [
        ({"name": "Rainy day"}, "Rainy day", "current"),
        ({"type": "savings"}, "Everyday", "savings"),
        ({}, "Everyday", "current"),
        ({"name": None, "type": None}, "Everyday", "current"),
    ],
)
def test_patch_keeps_a_value_that_the_body_does_not_have(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    change: dict[str, str | None],
    name: str,
    account_type: str,
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    response = browser.patch(f"/api/v1/accounts/{account['id']}", json=change)

    assert response.status_code == 200
    assert response.json() == account | {"name": name, "type": account_type}


def test_patch_removes_the_spaces_at_the_two_ends_of_the_name(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    response = browser.patch(f"/api/v1/accounts/{account['id']}", json={"name": "  Rainy day \n"})

    assert response.json()["name"] == "Rainy day"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", "", "String should have at least 1 character"),
        ("name", "   ", "String should have at least 1 character"),
        ("name", "a" * 101, "String should have at most 100 characters"),
        ("type", "loan", "Input should be 'cash', 'current', 'savings' or 'credit_card'"),
    ],
)
def test_patch_answers_422_with_a_clear_message_for_a_wrong_value(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], field: str, value: str, message: str
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    response = browser.patch(f"/api/v1/accounts/{account['id']}", json={field: value})

    assert response.status_code == 422
    assert problems_of(response) == [(["body", field], message)]
    assert browser.get(f"/api/v1/accounts/{account['id']}").json() == account


def test_patch_with_a_currency_does_not_change_the_currency(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    response = browser.patch(f"/api/v1/accounts/{account['id']}", json={"name": "Dollars", "currency": "USD"})

    assert response.status_code == 422
    assert problems_of(response) == [(["body", "currency"], "Extra inputs are not permitted")]
    # The name in the same body does not change too.
    assert browser.get(f"/api/v1/accounts/{account['id']}").json() == account


@pytest.mark.parametrize("role", [AccountRole.WRITER, AccountRole.READER])
def test_patch_of_a_member_who_is_not_an_owner_answers_403(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    join_as_grace: Callable[[str, AccountRole], None],
    role: AccountRole,
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    join_as_grace(account["id"], role)
    response = browser.patch(f"/api/v1/accounts/{account['id']}", json={"name": "Of Grace", "type": "savings"})

    assert response.status_code == 403
    assert response.json() == NO_RIGHT
    assert browser.get(f"/api/v1/accounts/{account['id']}").json() == account | {"role": role}


def test_patch_of_a_person_who_is_not_a_member_answers_404(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    sign_in_as_grace: Callable[[], None],
    session: Session,
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    sign_in_as_grace()
    response = browser.patch(f"/api/v1/accounts/{account['id']}", json={"name": "Of Grace"})

    assert response.status_code == 404
    assert response.json() == NOT_FOUND
    assert session.exec(select(Account).where(Account.id == uuid.UUID(account["id"]))).one().name == "Everyday"


def test_patch_answers_404_for_an_account_that_does_not_exist(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    response = browser.patch(f"/api/v1/accounts/{uuid.uuid4()}", json={"name": "Rainy day"})

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_delete_removes_the_account_and_its_member_rows(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()
    account_id = uuid.UUID(account["id"])

    response = browser.delete(f"/api/v1/accounts/{account['id']}")

    assert response.status_code == 204
    assert response.content == b""
    assert session.exec(select(Account).where(Account.id == account_id)).all() == []
    assert session.exec(select(AccountMember).where(AccountMember.account_id == account_id)).all() == []
    assert browser.get(f"/api/v1/accounts/{account['id']}").status_code == 404


def test_after_a_delete_the_list_of_each_member_does_not_show_the_account(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    sign_in_as_ada: Callable[[], None],
    sign_in_as_grace: Callable[[], None],
    join_as_grace: Callable[[str, AccountRole], None],
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()
    join_as_grace(account["id"], AccountRole.READER)
    assert browser.get("/api/v1/accounts").json() == [account | {"role": "reader"}]

    sign_in_as_ada()
    assert browser.delete(f"/api/v1/accounts/{account['id']}").status_code == 204

    assert browser.get("/api/v1/accounts").json() == []
    sign_in_as_grace()
    assert browser.get("/api/v1/accounts").json() == []


def test_delete_keeps_the_other_accounts_of_the_person(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    everyday = browser.post("/api/v1/accounts", json=EVERYDAY).json()
    savings = browser.post("/api/v1/accounts", json=EVERYDAY | {"name": "Rainy day"}).json()

    browser.delete(f"/api/v1/accounts/{everyday['id']}")

    assert browser.get("/api/v1/accounts").json() == [savings]


@pytest.mark.parametrize("role", [AccountRole.WRITER, AccountRole.READER])
def test_delete_of_a_member_who_is_not_an_owner_answers_403(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    join_as_grace: Callable[[str, AccountRole], None],
    role: AccountRole,
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    join_as_grace(account["id"], role)
    response = browser.delete(f"/api/v1/accounts/{account['id']}")

    assert response.status_code == 403
    assert response.json() == NO_RIGHT
    assert browser.get(f"/api/v1/accounts/{account['id']}").json() == account | {"role": role}


def test_delete_of_a_person_who_is_not_a_member_answers_404(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    sign_in_as_grace: Callable[[], None],
    session: Session,
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    sign_in_as_grace()
    response = browser.delete(f"/api/v1/accounts/{account['id']}")

    assert response.status_code == 404
    assert response.json() == NOT_FOUND
    assert session.exec(select(Account).where(Account.id == uuid.UUID(account["id"]))).one().name == "Everyday"


def test_delete_answers_404_for_an_account_that_does_not_exist(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()
    browser.delete(f"/api/v1/accounts/{account['id']}")

    # A second delete of the same account, and a delete of an ID that no account had.
    assert browser.delete(f"/api/v1/accounts/{account['id']}").json() == NOT_FOUND
    assert browser.delete(f"/api/v1/accounts/{uuid.uuid4()}").status_code == 404


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
def test_patch_and_delete_answer_422_for_an_id_that_is_not_a_uuid(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], method: str
) -> None:
    sign_in()

    response = browser.request(
        method, "/api/v1/accounts/1234", json={"name": "Rainy day"} if method == "PATCH" else None
    )

    assert response.status_code == 422
    assert [problem["loc"] for problem in response.json()["detail"]] == [["path", "account_id"]]


def test_the_list_of_members_of_a_new_account_has_only_its_owner(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    me = browser.get("/api/v1/me").json()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    response = browser.get(f"/api/v1/accounts/{account['id']}/members")

    assert response.status_code == 200
    # Only these four fields.
    assert response.json() == [
        {"user_id": me["id"], "email": "ada@example.com", "name": "Ada Lovelace", "role": "owner"}
    ]


def test_post_of_a_member_gives_the_person_access_at_once(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    sign_up_grace: Callable[[], dict[str, str]],
    sign_in_as_grace: Callable[[], None],
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()
    grace = sign_up_grace()

    response = browser.post(f"/api/v1/accounts/{account['id']}/members", json=GRACE_AS_READER)

    assert response.status_code == 201
    assert response.json() == {
        "user_id": grace["id"],
        "email": "grace@example.com",
        "name": "Grace Hopper",
        "role": "reader",
    }
    # The person does not accept an invitation.
    sign_in_as_grace()
    assert browser.get("/api/v1/accounts").json() == [account | {"role": "reader"}]
    assert browser.get(f"/api/v1/accounts/{account['id']}").json() == account | {"role": "reader"}


@pytest.mark.parametrize("role", AccountRole)
def test_post_of_a_member_gives_the_role_of_the_body(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    sign_up_grace: Callable[[], dict[str, str]],
    session: Session,
    role: AccountRole,
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()
    grace = sign_up_grace()

    response = browser.post(f"/api/v1/accounts/{account['id']}/members", json=GRACE_AS_READER | {"role": role})

    assert response.status_code == 201
    assert response.json()["role"] == role
    row = session.exec(select(AccountMember).where(AccountMember.user_id == uuid.UUID(grace["id"]))).one()
    assert (str(row.account_id), row.role) == (account["id"], role)


@pytest.mark.parametrize("email", ["GRACE@EXAMPLE.COM", "Grace@Example.com", "  grace@example.com \n"])
def test_post_of_a_member_finds_an_email_with_different_capital_letters(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    sign_up_grace: Callable[[], dict[str, str]],
    email: str,
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()
    grace = sign_up_grace()

    response = browser.post(f"/api/v1/accounts/{account['id']}/members", json=GRACE_AS_READER | {"email": email})

    assert response.status_code == 201
    # The answer has the email as the database has it.
    assert (response.json()["user_id"], response.json()["email"]) == (grace["id"], "grace@example.com")


def test_post_of_a_member_answers_404_for_an_email_that_nobody_signed_in_with(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], session: Session
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    response = browser.post(f"/api/v1/accounts/{account['id']}/members", json=GRACE_AS_READER)

    assert response.status_code == 404
    assert response.json() == {"detail": "Nobody with this email has signed in to Stillwater."}
    assert len(browser.get(f"/api/v1/accounts/{account['id']}/members").json()) == 1


def test_a_second_post_of_the_same_person_answers_409(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], sign_up_grace: Callable[[], dict[str, str]]
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()
    sign_up_grace()
    browser.post(f"/api/v1/accounts/{account['id']}/members", json=GRACE_AS_READER)

    response = browser.post(
        f"/api/v1/accounts/{account['id']}/members", json={"email": "Grace@Example.com", "role": "owner"}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "This person is already a member of the account."}
    # The second post does not change the role.
    members = browser.get(f"/api/v1/accounts/{account['id']}/members").json()
    assert [(member["email"], member["role"]) for member in members] == [
        ("ada@example.com", "owner"),
        ("grace@example.com", "reader"),
    ]


def test_post_of_a_member_answers_409_when_the_owner_gives_their_own_email(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    response = browser.post(
        f"/api/v1/accounts/{account['id']}/members", json={"email": "ada@example.com", "role": "reader"}
    )

    assert response.status_code == 409
    assert browser.get(f"/api/v1/accounts/{account['id']}").json()["role"] == "owner"


@pytest.mark.parametrize("role", [AccountRole.WRITER, AccountRole.READER])
@pytest.mark.parametrize("email", ["ada@example.com", "grace@example.com", "nobody@example.com"])
def test_post_of_a_member_by_a_member_who_is_not_an_owner_answers_403(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    join_as_grace: Callable[[str, AccountRole], None],
    role: AccountRole,
    email: str,
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    join_as_grace(account["id"], role)
    response = browser.post(f"/api/v1/accounts/{account['id']}/members", json={"email": email, "role": "owner"})

    # The answer is the same for each email, so the person does not learn if an email has signed in.
    assert response.status_code == 403
    assert response.json() == NO_RIGHT
    assert browser.get(f"/api/v1/accounts/{account['id']}").json()["role"] == role


@pytest.mark.parametrize("role", AccountRole)
def test_each_member_can_read_the_list_of_members(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    join_as_grace: Callable[[str, AccountRole], None],
    role: AccountRole,
) -> None:
    sign_in()
    ada = browser.get("/api/v1/me").json()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    join_as_grace(account["id"], role)
    response = browser.get(f"/api/v1/accounts/{account['id']}/members")

    assert response.status_code == 200
    grace = browser.get("/api/v1/me").json()
    # The list is in the order of the emails.
    assert response.json() == [
        {"user_id": ada["id"], "email": "ada@example.com", "name": "Ada Lovelace", "role": "owner"},
        {"user_id": grace["id"], "email": "grace@example.com", "name": "Grace Hopper", "role": role},
    ]


def test_the_two_member_routes_answer_404_for_a_person_who_is_not_a_member(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    sign_in_as_grace: Callable[[], None],
    sign_in_as_ada: Callable[[], None],
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()

    sign_in_as_grace()
    of_get = browser.get(f"/api/v1/accounts/{account['id']}/members")
    # A stranger cannot add themselves.
    of_post = browser.post(
        f"/api/v1/accounts/{account['id']}/members", json={"email": "grace@example.com", "role": "owner"}
    )

    assert (of_get.status_code, of_get.json()) == (404, NOT_FOUND)
    assert (of_post.status_code, of_post.json()) == (404, NOT_FOUND)
    assert browser.get("/api/v1/accounts").json() == []
    sign_in_as_ada()
    assert len(browser.get(f"/api/v1/accounts/{account['id']}/members").json()) == 1


def test_the_two_member_routes_answer_404_for_an_account_that_does_not_exist(
    browser: TestClient, sign_in: Callable[[], httpx2.Response]
) -> None:
    sign_in()

    of_get = browser.get(f"/api/v1/accounts/{uuid.uuid4()}/members")
    of_post = browser.post(f"/api/v1/accounts/{uuid.uuid4()}/members", json=GRACE_AS_READER)

    # The same answer as for the account of another person, so a stranger learns nothing.
    assert (of_get.status_code, of_get.json()) == (404, NOT_FOUND)
    assert (of_post.status_code, of_post.json()) == (404, NOT_FOUND)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("email", "", "String should have at least 1 character"),
        ("email", "   ", "String should have at least 1 character"),
        ("email", "a" * 321, "String should have at most 320 characters"),
        ("role", "admin", "Input should be 'owner', 'writer' or 'reader'"),
    ],
)
def test_post_of_a_member_answers_422_with_a_clear_message_for_a_wrong_value(
    browser: TestClient,
    sign_in: Callable[[], httpx2.Response],
    sign_up_grace: Callable[[], dict[str, str]],
    field: str,
    value: str,
    message: str,
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()
    sign_up_grace()

    response = browser.post(f"/api/v1/accounts/{account['id']}/members", json=GRACE_AS_READER | {field: value})

    assert response.status_code == 422
    assert problems_of(response) == [(["body", field], message)]
    assert len(browser.get(f"/api/v1/accounts/{account['id']}/members").json()) == 1


@pytest.mark.parametrize("field", ["email", "role"])
def test_post_of_a_member_answers_422_when_a_field_is_not_there(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], field: str
) -> None:
    sign_in()
    account = browser.post("/api/v1/accounts", json=EVERYDAY).json()
    values = dict(GRACE_AS_READER)
    del values[field]

    response = browser.post(f"/api/v1/accounts/{account['id']}/members", json=values)

    assert response.status_code == 422
    assert problems_of(response) == [(["body", field], "Field required")]


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_the_two_member_routes_answer_422_for_an_id_that_is_not_a_uuid(
    browser: TestClient, sign_in: Callable[[], httpx2.Response], method: str
) -> None:
    sign_in()

    response = browser.request(
        method, "/api/v1/accounts/1234/members", json=GRACE_AS_READER if method == "POST" else None
    )

    assert response.status_code == 422
    assert [problem["loc"] for problem in response.json()["detail"]] == [["path", "account_id"]]
