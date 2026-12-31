import pytest
from pydantic import ValidationError

from app.currencies import CURRENCY_DECIMALS
from app.models.account import AccountCreate, AccountType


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
