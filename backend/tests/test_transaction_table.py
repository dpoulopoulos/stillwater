import datetime
import uuid
from collections.abc import Callable

import pytest
from sqlalchemy import BigInteger, Date, DateTime, inspect
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models.account import Account
from app.models.category import Category, CategoryKind
from app.models.transaction import Transaction, TransactionKind
from app.models.user import User


def transactions_of(session: Session, account_id: uuid.UUID) -> list[Transaction]:
    """Give each transaction of the account, as the database has it."""
    session.expire_all()
    return list(session.exec(select(Transaction).where(Transaction.account_id == account_id)).all())


def test_the_database_keeps_an_expense(
    session: Session, account: Account, stored_ada: User, new_expense: Transaction
) -> None:
    session.add(new_expense)
    session.flush()
    expense_id = new_expense.id
    # Remove the expense from the memory of the session, so the next line reads the row of the database.
    session.expire_all()

    stored = session.exec(select(Transaction).where(Transaction.id == expense_id)).one()

    assert isinstance(stored.id, uuid.UUID)
    assert (stored.account_id, stored.created_by) == (account.id, stored_ada.id)
    assert (stored.kind, stored.amount, stored.date) == (TransactionKind.EXPENSE, 1250, datetime.date(2027, 1, 15))
    assert (stored.description, stored.category_id) == (None, None)
    assert (stored.counter_account_id, stored.counter_amount) == (None, None)
    assert datetime.datetime.now(datetime.UTC) - stored.created_at < datetime.timedelta(minutes=1)


def test_the_database_keeps_an_income(session: Session, account: Account, new_expense: Transaction) -> None:
    new_expense.kind = TransactionKind.INCOME
    session.add(new_expense)
    session.flush()

    assert [transaction.kind for transaction in transactions_of(session, account.id)] == [TransactionKind.INCOME]


def test_the_database_keeps_a_transfer(
    session: Session, account: Account, savings: Account, new_transfer: Transaction
) -> None:
    session.add(new_transfer)
    session.flush()

    [stored] = transactions_of(session, account.id)

    assert (stored.kind, stored.amount) == (TransactionKind.TRANSFER, 5000)
    # The two accounts have the same currency, so the transfer has no counter amount.
    assert (stored.counter_account_id, stored.counter_amount) == (savings.id, None)


def test_the_database_keeps_the_counter_amount_of_a_transfer(
    session: Session, account: Account, new_transfer: Transaction
) -> None:
    new_transfer.counter_amount = 5400
    session.add(new_transfer)
    session.flush()

    assert [transfer.counter_amount for transfer in transactions_of(session, account.id)] == [5400]


def test_the_database_keeps_the_time_zone_of_created_at(session: Session) -> None:
    columns = {column["name"]: column for column in inspect(session.connection()).get_columns("transaction")}

    created_at = columns["created_at"]["type"]

    assert isinstance(created_at, DateTime)
    assert created_at.timezone is True


def test_the_date_of_a_transaction_is_a_day_and_not_a_time(session: Session) -> None:
    columns = {column["name"]: column for column in inspect(session.connection()).get_columns("transaction")}

    assert isinstance(columns["date"]["type"], Date)


@pytest.mark.parametrize("column", ["amount", "counter_amount"])
def test_an_amount_is_a_64_bit_integer(session: Session, column: str) -> None:
    columns = {column["name"]: column for column in inspect(session.connection()).get_columns("transaction")}

    assert isinstance(columns[column]["type"], BigInteger)


def test_the_database_keeps_an_amount_that_is_too_large_for_32_bits(
    session: Session, account: Account, new_transfer: Transaction
) -> None:
    new_transfer.amount = 2**40
    new_transfer.counter_amount = 2**41
    session.add(new_transfer)
    session.flush()

    [stored] = transactions_of(session, account.id)

    assert (stored.amount, stored.counter_amount) == (2**40, 2**41)


def test_the_database_refuses_a_kind_that_is_not_in_the_list(session: Session, new_expense: Transaction) -> None:
    # The type check does not permit this kind. The database must refuse it too.
    new_expense.kind = "gift"  # type: ignore[assignment]
    session.add(new_expense)

    with pytest.raises(IntegrityError, match="ck_transaction_kind_valid"):
        session.flush()


@pytest.mark.parametrize("amount", [0, -1, -1250])
def test_the_database_refuses_an_amount_that_is_not_more_than_zero(
    session: Session, new_expense: Transaction, amount: int
) -> None:
    new_expense.amount = amount
    session.add(new_expense)

    with pytest.raises(IntegrityError, match="ck_transaction_amount_positive"):
        session.flush()


@pytest.mark.parametrize("counter_amount", [0, -1, -5400])
def test_the_database_refuses_a_counter_amount_that_is_not_more_than_zero(
    session: Session, new_transfer: Transaction, counter_amount: int
) -> None:
    new_transfer.counter_amount = counter_amount
    session.add(new_transfer)

    with pytest.raises(IntegrityError, match="ck_transaction_counter_amount_positive"):
        session.flush()


def test_the_database_refuses_a_transfer_with_no_counter_account(session: Session, new_transfer: Transaction) -> None:
    new_transfer.counter_account_id = None
    session.add(new_transfer)

    with pytest.raises(IntegrityError, match="ck_transaction_transfer_shape"):
        session.flush()


def test_the_database_refuses_a_transfer_with_a_category(
    session: Session,
    stored_ada: User,
    new_transfer: Transaction,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    new_transfer.category_id = add_category(stored_ada, "Food", CategoryKind.EXPENSE).id
    session.add(new_transfer)

    with pytest.raises(IntegrityError, match="ck_transaction_transfer_shape"):
        session.flush()


@pytest.mark.parametrize("kind", [TransactionKind.EXPENSE, TransactionKind.INCOME])
def test_the_database_refuses_a_counter_account_for_an_expense_and_for_an_income(
    session: Session, savings: Account, new_expense: Transaction, kind: TransactionKind
) -> None:
    new_expense.kind = kind
    new_expense.counter_account_id = savings.id
    session.add(new_expense)

    with pytest.raises(IntegrityError, match="ck_transaction_counter_only_for_transfer"):
        session.flush()


@pytest.mark.parametrize("kind", [TransactionKind.EXPENSE, TransactionKind.INCOME])
def test_the_database_refuses_a_counter_amount_for_an_expense_and_for_an_income(
    session: Session, new_expense: Transaction, kind: TransactionKind
) -> None:
    new_expense.kind = kind
    new_expense.counter_amount = 1250
    session.add(new_expense)

    with pytest.raises(IntegrityError, match="ck_transaction_counter_only_for_transfer"):
        session.flush()


def test_the_database_refuses_a_transfer_from_an_account_to_itself(
    session: Session, account: Account, new_transfer: Transaction
) -> None:
    new_transfer.counter_account_id = account.id
    session.add(new_transfer)

    with pytest.raises(IntegrityError, match="ck_transaction_counter_account_different"):
        session.flush()


@pytest.mark.parametrize("description", ["", "Lunch", "L" * 200])
def test_the_database_accepts_a_description_of_200_characters_at_most(
    session: Session, account: Account, new_expense: Transaction, description: str
) -> None:
    new_expense.description = description
    session.add(new_expense)
    session.flush()

    assert [expense.description for expense in transactions_of(session, account.id)] == [description]


def test_the_database_refuses_a_description_that_is_too_long(session: Session, new_expense: Transaction) -> None:
    new_expense.description = "L" * 201
    session.add(new_expense)

    with pytest.raises(IntegrityError, match="ck_transaction_description_length"):
        session.flush()


def test_a_transaction_stays_with_no_category_when_its_category_goes(
    session: Session,
    account: Account,
    stored_ada: User,
    new_expense: Transaction,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    new_expense.category_id = food.id
    session.add(new_expense)
    session.flush()
    assert [expense.category_id for expense in transactions_of(session, account.id)] == [food.id]

    session.delete(food)
    session.flush()

    [stored] = transactions_of(session, account.id)
    assert stored.category_id is None
    assert stored.amount == 1250


def test_the_transactions_go_when_their_account_goes(
    session: Session,
    account: Account,
    savings: Account,
    stored_ada: User,
    new_expense: Transaction,
) -> None:
    account_id = account.id
    of_savings = Transaction(
        account_id=savings.id,
        kind=TransactionKind.INCOME,
        amount=300,
        date=datetime.date(2027, 1, 16),
        created_by=stored_ada.id,
    )
    session.add_all([new_expense, of_savings])
    session.flush()

    session.delete(account)
    session.flush()

    assert transactions_of(session, account_id) == []
    # The transactions of the other account stay.
    assert [transaction.amount for transaction in transactions_of(session, savings.id)] == [300]


def test_a_transfer_goes_when_its_counter_account_goes(
    session: Session, account: Account, savings: Account, new_expense: Transaction, new_transfer: Transaction
) -> None:
    session.add_all([new_expense, new_transfer])
    session.flush()

    session.delete(savings)
    session.flush()

    # The expense stays. The transfer is gone, so the balance of the account is different now.
    assert [transaction.kind for transaction in transactions_of(session, account.id)] == [TransactionKind.EXPENSE]


def test_the_database_keeps_a_user_who_recorded_a_transaction(
    session: Session, stored_ada: User, new_expense: Transaction
) -> None:
    session.add(new_expense)
    session.flush()
    # The column has no delete rule, so the database refuses to remove the user.
    session.delete(stored_ada)

    with pytest.raises(IntegrityError, match="fk_transaction_created_by_user"):
        session.flush()


def test_a_transaction_needs_an_account_that_is_in_the_database(session: Session, new_expense: Transaction) -> None:
    new_expense.account_id = uuid.uuid4()
    session.add(new_expense)

    with pytest.raises(IntegrityError, match="fk_transaction_account_id_account"):
        session.flush()


def test_a_transfer_needs_a_counter_account_that_is_in_the_database(
    session: Session, new_transfer: Transaction
) -> None:
    new_transfer.counter_account_id = uuid.uuid4()
    session.add(new_transfer)

    with pytest.raises(IntegrityError, match="fk_transaction_counter_account_id_account"):
        session.flush()


def test_a_transaction_needs_a_category_that_is_in_the_database(session: Session, new_expense: Transaction) -> None:
    new_expense.category_id = uuid.uuid4()
    session.add(new_expense)

    with pytest.raises(IntegrityError, match="fk_transaction_category_id_category"):
        session.flush()


def test_a_transaction_needs_a_user_who_is_in_the_database(
    session: Session, new_expense: Transaction, user_id: uuid.UUID
) -> None:
    new_expense.created_by = user_id
    session.add(new_expense)

    with pytest.raises(IntegrityError, match="fk_transaction_created_by_user"):
        session.flush()


def test_the_database_has_an_index_for_the_list_of_an_account_by_date(session: Session) -> None:
    indexes = {index["name"]: index for index in inspect(session.connection()).get_indexes("transaction")}

    assert indexes["ix_transaction_account_id_date"]["column_names"] == ["account_id", "date"]


def test_the_database_has_an_index_on_the_counter_account(session: Session) -> None:
    indexes = {index["name"]: index for index in inspect(session.connection()).get_indexes("transaction")}

    assert indexes["ix_transaction_counter_account_id"]["column_names"] == ["counter_account_id"]
