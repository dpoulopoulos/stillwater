import pytest
from pydantic import ValidationError

from app.currencies import CURRENCY_DECIMALS
from app.models.account import (
    AccountCreate,
    AccountMemberCreate,
    AccountMemberUpdate,
    AccountRole,
    AccountType,
    AccountUpdate,
)


def messages_of(error: ValidationError) -> list[tuple[tuple[int | str, ...], str]]:
    """Give the field and the message of each problem."""
    return [(problem["loc"], problem["msg"]) for problem in error.errors()]


def test_a_new_account_has_a_name_a_type_and_a_currency() -> None:
    account = AccountCreate.model_validate({"name": "Everyday", "type": "current", "currency": "EUR"})

    assert (account.name, account.type, account.currency) == ("Everyday", AccountType.CURRENT, "EUR")


@pytest.mark.parametrize("name", ["  Everyday", "Everyday  ", " \t Everyday \n "])
def test_the_spaces_at_the_two_ends_of_the_name_go(name: str) -> None:
    assert AccountCreate.model_validate({"name": name, "type": "current", "currency": "EUR"}).name == "Everyday"


def test_the_spaces_inside_the_name_stay() -> None:
    account = AccountCreate.model_validate({"name": " Rainy  day ", "type": "savings", "currency": "EUR"})

    assert account.name == "Rainy  day"


@pytest.mark.parametrize("name", ["", " ", " \t\n "])
def test_an_empty_name_is_refused(name: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountCreate.model_validate({"name": name, "type": "current", "currency": "EUR"})

    assert messages_of(refusal.value) == [(("name",), "String should have at least 1 character")]


def test_a_name_of_100_characters_is_accepted() -> None:
    # The spaces at the two ends do not count.
    account = AccountCreate.model_validate({"name": f"  {'a' * 100}  ", "type": "current", "currency": "EUR"})

    assert account.name == "a" * 100


def test_a_name_of_101_characters_is_refused() -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountCreate.model_validate({"name": "a" * 101, "type": "current", "currency": "EUR"})

    assert messages_of(refusal.value) == [(("name",), "String should have at most 100 characters")]


@pytest.mark.parametrize("account_type", AccountType)
def test_each_type_of_the_list_is_accepted(account_type: AccountType) -> None:
    account = AccountCreate.model_validate({"name": "Everyday", "type": account_type.value, "currency": "EUR"})

    assert account.type is account_type


@pytest.mark.parametrize("account_type", ["", "loan", "Current", "CASH"])
def test_a_type_that_is_not_in_the_list_is_refused(account_type: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountCreate.model_validate({"name": "Everyday", "type": account_type, "currency": "EUR"})

    assert messages_of(refusal.value) == [
        (("type",), "Input should be 'cash', 'current', 'savings' or 'credit_card'"),
    ]


@pytest.mark.parametrize("currency", CURRENCY_DECIMALS)
def test_each_currency_of_the_table_is_accepted(currency: str) -> None:
    account = AccountCreate.model_validate({"name": "Everyday", "type": "current", "currency": currency})

    assert account.currency == currency


@pytest.mark.parametrize(
    "currency",
    [
        "",
        # The code is correct only in capital letters.
        "eur",
        " EUR ",
        "EURO",
        "€",
        # Three capital letters, but not a code of the list.
        "ABC",
        # Gold. The list gives it no decimals.
        "XAU",
    ],
)
def test_a_currency_that_is_not_an_iso_4217_code_is_refused(currency: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountCreate.model_validate({"name": "Everyday", "type": "current", "currency": currency})

    assert messages_of(refusal.value) == [
        (("currency",), "The currency must be an ISO 4217 code in capital letters, for example EUR."),
    ]


@pytest.mark.parametrize("field", ["name", "type", "currency"])
def test_each_field_is_necessary(field: str) -> None:
    values = {"name": "Everyday", "type": "current", "currency": "EUR"}
    del values[field]

    with pytest.raises(ValidationError) as refusal:
        AccountCreate.model_validate(values)

    assert messages_of(refusal.value) == [((field,), "Field required")]


def test_a_change_can_have_a_name_and_a_type() -> None:
    change = AccountUpdate.model_validate({"name": "Rainy day", "type": "savings"})

    assert (change.name, change.type) == ("Rainy day", AccountType.SAVINGS)


@pytest.mark.parametrize(
    ("values", "name", "account_type"),
    [
        ({"name": "Rainy day"}, "Rainy day", None),
        ({"type": "savings"}, None, AccountType.SAVINGS),
        ({}, None, None),
        # A value of null is the same as no value.
        ({"name": None, "type": None}, None, None),
    ],
)
def test_each_field_of_a_change_is_optional(
    values: dict[str, str | None], name: str | None, account_type: AccountType | None
) -> None:
    change = AccountUpdate.model_validate(values)

    assert (change.name, change.type) == (name, account_type)


def test_the_spaces_at_the_two_ends_of_the_new_name_go() -> None:
    assert AccountUpdate.model_validate({"name": " \t Rainy  day \n "}).name == "Rainy  day"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", "", "String should have at least 1 character"),
        ("name", "   ", "String should have at least 1 character"),
        ("name", "a" * 101, "String should have at most 100 characters"),
        ("type", "loan", "Input should be 'cash', 'current', 'savings' or 'credit_card'"),
    ],
)
def test_a_change_has_the_same_rules_as_a_new_account(field: str, value: str, message: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountUpdate.model_validate({field: value})

    assert messages_of(refusal.value) == [((field,), message)]


def test_a_new_name_of_100_characters_is_accepted() -> None:
    assert AccountUpdate.model_validate({"name": "a" * 100}).name == "a" * 100


@pytest.mark.parametrize("currency", ["USD", "EUR", "", None])
def test_a_change_of_the_currency_is_refused(currency: str | None) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountUpdate.model_validate({"name": "Rainy day", "currency": currency})

    assert messages_of(refusal.value) == [(("currency",), "Extra inputs are not permitted")]


@pytest.mark.parametrize("field", ["id", "role", "created_at", "balance"])
def test_a_change_of_a_field_that_a_client_cannot_set_is_refused(field: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountUpdate.model_validate({field: "a value"})

    assert messages_of(refusal.value) == [((field,), "Extra inputs are not permitted")]


@pytest.mark.parametrize("role", AccountRole)
def test_a_new_member_has_an_email_and_a_role(role: AccountRole) -> None:
    member = AccountMemberCreate.model_validate({"email": "grace@example.com", "role": role.value})

    assert (member.email, member.role) == ("grace@example.com", role)


def test_the_spaces_at_the_two_ends_of_the_email_go() -> None:
    member = AccountMemberCreate.model_validate({"email": " \t Grace@Example.com \n", "role": "reader"})

    # The capital letters stay. The search of the user ignores them.
    assert member.email == "Grace@Example.com"


@pytest.mark.parametrize("email", ["", " ", " \t\n "])
def test_an_empty_email_is_refused(email: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountMemberCreate.model_validate({"email": email, "role": "reader"})

    assert messages_of(refusal.value) == [(("email",), "String should have at least 1 character")]


def test_an_email_of_321_characters_is_refused() -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountMemberCreate.model_validate({"email": "a" * 321, "role": "reader"})

    assert messages_of(refusal.value) == [(("email",), "String should have at most 320 characters")]


@pytest.mark.parametrize("role", ["", "admin", "Owner", "READER"])
def test_a_role_that_is_not_in_the_list_is_refused(role: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountMemberCreate.model_validate({"email": "grace@example.com", "role": role})

    assert messages_of(refusal.value) == [(("role",), "Input should be 'owner', 'writer' or 'reader'")]


@pytest.mark.parametrize("field", ["email", "role"])
def test_each_field_of_a_new_member_is_necessary(field: str) -> None:
    values = {"email": "grace@example.com", "role": "reader"}
    del values[field]

    with pytest.raises(ValidationError) as refusal:
        AccountMemberCreate.model_validate(values)

    assert messages_of(refusal.value) == [((field,), "Field required")]


@pytest.mark.parametrize("role", AccountRole)
def test_a_change_of_a_member_has_a_role(role: AccountRole) -> None:
    assert AccountMemberUpdate.model_validate({"role": role.value}).role is role


@pytest.mark.parametrize("role", ["", "admin", "Owner", None])
def test_a_change_of_a_member_to_a_role_that_is_not_in_the_list_is_refused(role: str | None) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountMemberUpdate.model_validate({"role": role})

    assert messages_of(refusal.value) == [(("role",), "Input should be 'owner', 'writer' or 'reader'")]


def test_a_change_of_a_member_needs_a_role() -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountMemberUpdate.model_validate({})

    assert messages_of(refusal.value) == [(("role",), "Field required")]


@pytest.mark.parametrize("field", ["email", "user_id", "account_id", "name"])
def test_a_change_of_a_member_can_change_only_the_role(field: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountMemberUpdate.model_validate({"role": "reader", field: "a value"})

    assert messages_of(refusal.value) == [((field,), "Extra inputs are not permitted")]


def test_a_new_account_with_no_opening_balance_starts_at_zero() -> None:
    account = AccountCreate.model_validate({"name": "Everyday", "type": "current", "currency": "EUR"})

    assert account.opening_balance == 0


# The last two are the largest and the smallest value of the column.
@pytest.mark.parametrize("opening_balance", [10000, 0, -25000, 2**63 - 1, -(2**63)])
def test_an_opening_balance_can_have_each_sign(opening_balance: int) -> None:
    account = AccountCreate.model_validate(
        {"name": "Card", "type": "credit_card", "currency": "EUR", "opening_balance": opening_balance}
    )

    assert account.opening_balance == opening_balance


@pytest.mark.parametrize(
    ("opening_balance", "message"),
    [
        (2**63, "Input should be less than or equal to 9223372036854775807"),
        (-(2**63) - 1, "Input should be greater than or equal to -9223372036854775808"),
        (10.5, "Input should be a valid integer"),
        (10.0, "Input should be a valid integer"),
        ("100", "Input should be a valid integer"),
        (True, "Input should be a valid integer"),
        (None, "Input should be a valid integer"),
    ],
)
def test_an_opening_balance_that_is_not_an_integer_of_the_column_is_refused(
    opening_balance: object, message: str
) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountCreate.model_validate(
            {"name": "Everyday", "type": "current", "currency": "EUR", "opening_balance": opening_balance}
        )

    assert messages_of(refusal.value) == [(("opening_balance",), message)]


@pytest.mark.parametrize("opening_balance", [10000, 0, -25000])
def test_a_change_can_have_an_opening_balance(opening_balance: int) -> None:
    assert AccountUpdate.model_validate({"opening_balance": opening_balance}).opening_balance == opening_balance


def test_a_change_with_no_opening_balance_has_no_value_for_it() -> None:
    assert AccountUpdate.model_validate({"name": "Everyday"}).opening_balance is None
    assert AccountUpdate.model_validate({"opening_balance": None}).opening_balance is None


@pytest.mark.parametrize(
    ("opening_balance", "message"),
    [
        (2**63, "Input should be less than or equal to 9223372036854775807"),
        (-(2**63) - 1, "Input should be greater than or equal to -9223372036854775808"),
        (10.5, "Input should be a valid integer"),
        ("100", "Input should be a valid integer"),
    ],
)
def test_a_change_has_the_same_rules_for_the_opening_balance(opening_balance: object, message: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        AccountUpdate.model_validate({"opening_balance": opening_balance})

    assert messages_of(refusal.value) == [(("opening_balance",), message)]
