import datetime
import uuid
from typing import Any

import pytest
from pydantic import ValidationError

from app.models.transaction import (
    MAX_AMOUNT,
    MAX_OFFSET,
    TransactionCreate,
    TransactionKind,
    TransactionPage,
    TransactionQuery,
    TransactionUpdate,
)

LUNCH: dict[str, Any] = {"kind": "expense", "amount": 1250, "date": "2027-01-15"}
SAVING: dict[str, Any] = {
    "kind": "transfer",
    "amount": 5000,
    "date": "2027-01-15",
    "counter_account_id": "6f1c1a52-0b8e-4c55-9d0a-3a4f3f1f8a11",
}


def messages_of(error: ValidationError) -> list[tuple[tuple[int | str, ...], str]]:
    """Give the field and the message of each problem."""
    return [(problem["loc"], problem["msg"]) for problem in error.errors()]


@pytest.mark.parametrize("kind", ["expense", "income"])
def test_a_new_expense_and_a_new_income_have_a_kind_an_amount_and_a_date(kind: str) -> None:
    transaction = TransactionCreate.model_validate_json(f'{{"kind": "{kind}", "amount": 1250, "date": "2027-01-15"}}')

    assert (transaction.kind, transaction.amount, transaction.date) == (kind, 1250, datetime.date(2027, 1, 15))


def test_a_new_transaction_needs_no_description_and_no_category() -> None:
    transaction = TransactionCreate.model_validate(LUNCH)

    assert (transaction.description, transaction.category_id) == (None, None)


def test_a_new_transaction_can_have_a_description_and_a_category() -> None:
    category_id = uuid.uuid4()

    transaction = TransactionCreate.model_validate(LUNCH | {"description": "Lunch", "category_id": str(category_id)})

    assert (transaction.description, transaction.category_id) == ("Lunch", category_id)


@pytest.mark.parametrize("kind", ["refund", "", "Expense", "INCOME", "Transfer"])
def test_a_kind_that_is_not_one_of_the_three_is_refused(kind: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(LUNCH | {"kind": kind})

    assert messages_of(refusal.value) == [(("kind",), "Input should be 'expense', 'income' or 'transfer'")]


def test_a_new_transfer_has_a_counter_account() -> None:
    counter_account_id = uuid.uuid4()

    transfer = TransactionCreate.model_validate_json(
        f'{{"kind": "transfer", "amount": 5000, "date": "2027-01-15", "counter_account_id": "{counter_account_id}"}}'
    )

    assert (transfer.kind, transfer.amount, transfer.counter_account_id) == ("transfer", 5000, counter_account_id)
    assert (transfer.counter_amount, transfer.category_id, transfer.description) == (None, None, None)


def test_a_new_transfer_can_have_a_counter_amount_and_a_description() -> None:
    transfer = TransactionCreate.model_validate(SAVING | {"counter_amount": 5400, "description": " To savings "})

    assert (transfer.amount, transfer.counter_amount, transfer.description) == (5000, 5400, "To savings")


@pytest.mark.parametrize("values", [{}, {"counter_account_id": None}])
def test_a_transfer_with_no_counter_account_is_refused(values: dict[str, None]) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate({"kind": "transfer", "amount": 5000, "date": "2027-01-15"} | values)

    assert messages_of(refusal.value) == [(("counter_account_id",), "A transfer needs a counter account.")]


def test_a_transfer_with_a_category_is_refused() -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(SAVING | {"category_id": str(uuid.uuid4())})

    assert messages_of(refusal.value) == [(("category_id",), "A transfer has no category.")]


@pytest.mark.parametrize("kind", ["expense", "income"])
def test_a_counter_account_and_a_counter_amount_are_refused_for_an_expense_and_an_income(kind: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(
            LUNCH | {"kind": kind, "counter_account_id": str(uuid.uuid4()), "counter_amount": 5400}
        )

    assert messages_of(refusal.value) == [
        (("counter_account_id",), "Only a transfer has a counter account."),
        (("counter_amount",), "Only a transfer has a counter amount."),
    ]


def test_null_is_accepted_for_a_value_that_the_kind_does_not_have() -> None:
    # A form sends each field, also the ones that a transaction of this kind does not have.
    expense = TransactionCreate.model_validate(LUNCH | {"counter_account_id": None, "counter_amount": None})
    transfer = TransactionCreate.model_validate(SAVING | {"category_id": None, "counter_amount": None})

    assert (expense.counter_account_id, expense.counter_amount) == (None, None)
    assert (transfer.category_id, transfer.counter_amount) == (None, None)


@pytest.mark.parametrize(
    ("counter_amount", "message"),
    [
        (0, "Input should be greater than 0"),
        (-5400, "Input should be greater than 0"),
        (54.5, "Input should be a valid integer"),
        ("5400", "Input should be a valid integer"),
        (MAX_AMOUNT + 1, f"Input should be less than or equal to {MAX_AMOUNT}"),
    ],
)
def test_a_counter_amount_has_the_rules_of_an_amount(counter_amount: int | float | str, message: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(SAVING | {"counter_amount": counter_amount})

    assert messages_of(refusal.value) == [(("counter_amount",), message)]


def test_a_counter_account_id_that_is_not_a_uuid_is_refused() -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(SAVING | {"counter_account_id": "1234"})

    assert [problem["loc"] for problem in refusal.value.errors()] == [("counter_account_id",)]


def test_a_wrong_kind_is_the_only_problem_of_values_with_a_counter_account() -> None:
    # The rules of the counter account depend on the kind. With no kind, they tell nothing.
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(SAVING | {"kind": "refund", "category_id": str(uuid.uuid4())})

    assert [problem["loc"] for problem in refusal.value.errors()] == [("kind",)]


@pytest.mark.parametrize("amount", [0, -1, -1250])
def test_an_amount_that_is_not_more_than_zero_is_refused(amount: int) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(LUNCH | {"amount": amount})

    assert messages_of(refusal.value) == [(("amount",), "Input should be greater than 0")]


@pytest.mark.parametrize("amount", ["12.5", "12.0", '"1250"', "true", "null"])
def test_an_amount_that_is_not_an_integer_is_refused(amount: str) -> None:
    # The text is the value as it is in the JSON of a request.
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate_json(f'{{"kind": "expense", "amount": {amount}, "date": "2027-01-15"}}')

    assert messages_of(refusal.value) == [(("amount",), "Input should be a valid integer")]


def test_the_largest_amount_of_the_database_is_accepted() -> None:
    # The column is a 64-bit integer.
    assert MAX_AMOUNT == 2**63 - 1
    assert TransactionCreate.model_validate(LUNCH | {"amount": MAX_AMOUNT}).amount == MAX_AMOUNT


def test_an_amount_that_is_too_large_for_the_database_is_refused() -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(LUNCH | {"amount": MAX_AMOUNT + 1})

    assert messages_of(refusal.value) == [(("amount",), f"Input should be less than or equal to {MAX_AMOUNT}")]


@pytest.mark.parametrize(
    "date", ['"2027-01-15T10:30:00"', '"15/01/2027"', '"2027-02-30"', '""', "0", "20270115", "null"]
)
def test_a_date_that_is_not_a_day_in_the_iso_format_is_refused(date: str) -> None:
    # The text is the value as it is in the JSON of a request.
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate_json(f'{{"kind": "expense", "amount": 1250, "date": {date}}}')

    assert [problem["loc"] for problem in refusal.value.errors()] == [("date",)]


def test_the_spaces_at_the_two_ends_of_the_description_go_and_the_spaces_inside_stay() -> None:
    transaction = TransactionCreate.model_validate(LUNCH | {"description": " \t Lunch  with Grace \n "})

    assert transaction.description == "Lunch  with Grace"


@pytest.mark.parametrize("description", ["", " ", " \t\n "])
def test_an_empty_description_is_refused(description: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(LUNCH | {"description": description})

    assert messages_of(refusal.value) == [(("description",), "String should have at least 1 character")]


def test_a_description_of_200_characters_is_accepted() -> None:
    # The spaces at the two ends do not count.
    transaction = TransactionCreate.model_validate(LUNCH | {"description": f"  {'a' * 200}  "})

    assert transaction.description == "a" * 200


def test_a_description_of_201_characters_is_refused() -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(LUNCH | {"description": "a" * 201})

    assert messages_of(refusal.value) == [(("description",), "String should have at most 200 characters")]


def test_a_category_id_that_is_not_a_uuid_is_refused() -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(LUNCH | {"category_id": "1234"})

    assert [problem["loc"] for problem in refusal.value.errors()] == [("category_id",)]


@pytest.mark.parametrize("field", ["kind", "amount", "date"])
def test_the_kind_the_amount_and_the_date_of_a_new_transaction_are_necessary(field: str) -> None:
    values = dict(LUNCH)
    del values[field]

    with pytest.raises(ValidationError) as refusal:
        TransactionCreate.model_validate(values)

    assert messages_of(refusal.value) == [((field,), "Field required")]


def test_a_change_of_a_transaction_has_only_the_fields_that_the_client_gave() -> None:
    assert TransactionUpdate.model_validate({}).model_dump(exclude_unset=True) == {}
    assert TransactionUpdate.model_validate({"amount": 990}).model_dump(exclude_unset=True) == {"amount": 990}


def test_a_change_of_a_transaction_can_have_each_of_its_five_fields() -> None:
    category_id = uuid.uuid4()

    change = TransactionUpdate.model_validate_json(
        f'{{"amount": 990, "date": "2027-01-16", "description": " Dinner ", "category_id": "{category_id}",'
        ' "counter_amount": 1070}'
    )

    assert change.model_dump(exclude_unset=True) == {
        "amount": 990,
        "date": datetime.date(2027, 1, 16),
        "description": "Dinner",
        "category_id": category_id,
        "counter_amount": 1070,
    }


@pytest.mark.parametrize("field", ["description", "category_id", "counter_amount"])
def test_a_change_with_null_removes_the_description_the_category_or_the_counter_amount(field: str) -> None:
    # The field is in the values of the change, so it is different from a field that the client did not give.
    assert TransactionUpdate.model_validate({field: None}).model_dump(exclude_unset=True) == {field: None}


@pytest.mark.parametrize("field", ["amount", "date"])
def test_a_change_with_null_for_the_amount_or_the_date_is_refused(field: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionUpdate.model_validate({field: None})

    assert messages_of(refusal.value) == [
        ((field,), "A transaction always has this value. To keep the value, do not send the field.")
    ]


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("amount", 0, "Input should be greater than 0"),
        ("amount", -5, "Input should be greater than 0"),
        ("amount", 12.5, "Input should be a valid integer"),
        ("amount", MAX_AMOUNT + 1, f"Input should be less than or equal to {MAX_AMOUNT}"),
        ("description", "", "String should have at least 1 character"),
        ("description", "a" * 201, "String should have at most 200 characters"),
        # A counter amount is an amount, so it has the rules of the amount.
        ("counter_amount", 0, "Input should be greater than 0"),
        ("counter_amount", -5, "Input should be greater than 0"),
        ("counter_amount", 12.5, "Input should be a valid integer"),
        ("counter_amount", "1070", "Input should be a valid integer"),
        ("counter_amount", MAX_AMOUNT + 1, f"Input should be less than or equal to {MAX_AMOUNT}"),
    ],
)
def test_a_new_value_has_the_same_rules_as_the_value_of_a_new_transaction(
    field: str, value: int | float | str, message: str
) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionUpdate.model_validate({field: value})

    assert messages_of(refusal.value) == [((field,), message)]


def test_a_new_date_has_the_same_rules_as_the_date_of_a_new_transaction() -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionUpdate.model_validate_json('{"date": 0}')

    assert [problem["loc"] for problem in refusal.value.errors()] == [("date",)]


@pytest.mark.parametrize(
    "field", ["kind", "account_id", "currency", "created_by", "created_at", "id", "counter_account_id", "category"]
)
def test_a_change_of_a_transaction_can_change_only_its_five_fields(field: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionUpdate.model_validate({"amount": 990, field: "a value"})

    assert messages_of(refusal.value) == [((field,), "Extra inputs are not permitted")]


def test_the_schema_of_a_change_shows_null_only_for_the_fields_that_accept_it() -> None:
    fields = TransactionUpdate.model_json_schema()["properties"]

    accepts_null = {name: {"type": "null"} in field["anyOf"] for name, field in fields.items()}
    assert accepts_null == {
        "amount": False,
        "date": False,
        "description": True,
        "category_id": True,
        "counter_amount": True,
    }


def test_a_query_with_no_values_has_no_filters_and_gives_the_first_page_of_50() -> None:
    query = TransactionQuery.model_validate({})

    assert query.model_dump() == {
        "account_id": None,
        "kind": None,
        "category_id": None,
        "date_from": None,
        "date_to": None,
        "min_amount": None,
        "max_amount": None,
        "q": None,
        "limit": 50,
        "offset": 0,
    }


def test_a_query_reads_each_filter_from_the_text_of_a_url() -> None:
    account_id, category_id = uuid.uuid4(), uuid.uuid4()

    # Each value of a URL is a text.
    query = TransactionQuery.model_validate(
        {
            "account_id": str(account_id),
            "kind": "expense",
            "category_id": str(category_id),
            "from": "2027-01-01",
            "to": "2027-01-31",
            "min_amount": "100",
            "max_amount": "5000",
            "q": "lunch",
            "limit": "20",
            "offset": "40",
        }
    )

    assert (query.account_id, query.kind, query.category_id) == (account_id, TransactionKind.EXPENSE, category_id)
    assert (query.date_from, query.date_to) == (datetime.date(2027, 1, 1), datetime.date(2027, 1, 31))
    assert (query.min_amount, query.max_amount, query.q) == (100, 5000, "lunch")
    assert (query.limit, query.offset) == (20, 40)


@pytest.mark.parametrize("name", ["date_from", "date_to"])
def test_the_two_dates_of_a_query_have_only_the_names_from_and_to(name: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionQuery.model_validate({name: "2027-01-01"})

    assert messages_of(refusal.value) == [((name,), "Extra inputs are not permitted")]


@pytest.mark.parametrize("name", ["category", "account", "search", "page", "sort", "amount"])
def test_a_query_refuses_a_value_that_is_not_one_of_its_ten(name: str) -> None:
    # A filter with a wrong name would give more transactions than the client asked for.
    with pytest.raises(ValidationError) as refusal:
        TransactionQuery.model_validate({name: "1"})

    assert messages_of(refusal.value) == [((name,), "Extra inputs are not permitted")]


@pytest.mark.parametrize("kind", ["refund", "", "Expense"])
def test_a_query_refuses_a_kind_that_is_not_one_of_the_three(kind: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionQuery.model_validate({"kind": kind})

    assert messages_of(refusal.value) == [(("kind",), "Input should be 'expense', 'income' or 'transfer'")]


@pytest.mark.parametrize("name", ["account_id", "category_id"])
def test_a_query_refuses_an_id_that_is_not_a_uuid(name: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionQuery.model_validate({name: "groceries"})

    assert [field for field, _ in messages_of(refusal.value)] == [(name,)]


@pytest.mark.parametrize("name", ["from", "to"])
@pytest.mark.parametrize(
    "date", ["0", "86400", "20270115", "2027-01-15T00:00:00", "2027-1-15", "15/01/2027", "tomorrow", ""]
)
def test_a_query_refuses_a_date_that_is_not_a_day_in_the_iso_format(name: str, date: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionQuery.model_validate({name: date})

    assert messages_of(refusal.value) == [((name,), "Input should be a valid date in the format YYYY-MM-DD")]


def test_a_query_refuses_a_day_that_no_calendar_has() -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionQuery.model_validate({"from": "2027-02-30"})

    assert [field for field, _ in messages_of(refusal.value)] == [("from",)]


@pytest.mark.parametrize("name", ["min_amount", "max_amount"])
def test_the_limits_of_the_amount_go_from_zero_to_the_largest_amount_of_the_database(name: str) -> None:
    assert getattr(TransactionQuery.model_validate({name: "0"}), name) == 0
    assert getattr(TransactionQuery.model_validate({name: str(MAX_AMOUNT)}), name) == MAX_AMOUNT


@pytest.mark.parametrize("name", ["min_amount", "max_amount"])
@pytest.mark.parametrize("amount", ["-1", str(MAX_AMOUNT + 1), "12.5", "1e3", "ten", ""])
def test_a_query_refuses_a_limit_of_the_amount_that_is_not_an_integer_in_the_range(name: str, amount: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionQuery.model_validate({name: amount})

    assert [field for field, _ in messages_of(refusal.value)] == [(name,)]


def test_the_spaces_at_the_two_ends_of_the_search_text_go_and_the_spaces_inside_stay() -> None:
    assert TransactionQuery.model_validate({"q": "  a  b \n"}).q == "a  b"


@pytest.mark.parametrize("q", ["", " ", " \t\n "])
def test_a_query_refuses_an_empty_search_text(q: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionQuery.model_validate({"q": q})

    assert messages_of(refusal.value) == [(("q",), "String should have at least 1 character")]


def test_the_search_text_has_200_characters_at_most() -> None:
    assert TransactionQuery.model_validate({"q": "a" * 200}).q == "a" * 200
    with pytest.raises(ValidationError) as refusal:
        TransactionQuery.model_validate({"q": "a" * 201})

    assert messages_of(refusal.value) == [(("q",), "String should have at most 200 characters")]


@pytest.mark.parametrize("limit", ["1", "200"])
def test_a_page_has_from_1_to_200_transactions(limit: str) -> None:
    assert TransactionQuery.model_validate({"limit": limit}).limit == int(limit)


@pytest.mark.parametrize("limit", ["0", "-1", "201", "1000", "many", ""])
def test_a_query_refuses_a_page_that_is_empty_or_too_large(limit: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionQuery.model_validate({"limit": limit})

    assert [field for field, _ in messages_of(refusal.value)] == [("limit",)]


def test_the_largest_offset_of_the_database_is_accepted() -> None:
    assert TransactionQuery.model_validate({"offset": str(MAX_OFFSET)}).offset == MAX_OFFSET == 2**63 - 1


@pytest.mark.parametrize("offset", ["-1", str(2**63), "1.5", "first", ""])
def test_a_query_refuses_an_offset_that_is_negative_or_too_large_for_the_database(offset: str) -> None:
    with pytest.raises(ValidationError) as refusal:
        TransactionQuery.model_validate({"offset": offset})

    assert [field for field, _ in messages_of(refusal.value)] == [("offset",)]


def test_a_page_has_its_transactions_and_the_number_of_all_the_transactions() -> None:
    page = TransactionPage(items=[], total=120)

    assert page.model_dump() == {"items": [], "total": 120}
