import re

import pytest

from app.currencies import CURRENCY_DECIMALS


@pytest.mark.parametrize(
    ("code", "decimals"),
    [
        ("EUR", 2),
        ("USD", 2),
        # One yen has no smaller part.
        ("JPY", 0),
        ("KWD", 3),
        ("CLF", 4),
    ],
)
def test_a_currency_has_its_number_of_decimals(code: str, decimals: int) -> None:
    assert CURRENCY_DECIMALS[code] == decimals


def test_the_table_has_each_currency_of_the_list() -> None:
    # The number of the codes with decimals in the list of 2026-09-17. A code that is there two
    # times, or not there, changes this number.
    assert len(CURRENCY_DECIMALS) == 165


def test_each_code_has_the_shape_that_the_database_accepts() -> None:
    # The same rule as the check rule of the account table.
    assert [code for code in CURRENCY_DECIMALS if not re.fullmatch("[A-Z]{3}", code)] == []


def test_each_number_of_decimals_is_one_that_the_list_uses() -> None:
    assert set(CURRENCY_DECIMALS.values()) == {0, 2, 3, 4}


@pytest.mark.parametrize(
    "code",
    [
        # Gold. The list gives it no decimals, so an integer count of its smallest part has no meaning.
        "XAU",
        # The code for "no currency".
        "XXX",
        # The code for tests.
        "XTS",
        # The German mark. It is no longer in the list.
        "DEM",
        "eur",
    ],
)
def test_a_code_with_no_decimals_in_the_list_is_not_a_currency(code: str) -> None:
    assert code not in CURRENCY_DECIMALS
