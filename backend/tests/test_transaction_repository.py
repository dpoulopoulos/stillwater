import uuid
from collections.abc import Callable

from sqlmodel import Session

from app.models.account import Account
from app.models.transaction import Transaction, TransactionKind
from app.repositories.transaction import TransactionRepository


def test_the_repository_saves_and_finds_a_transaction(session: Session, new_transfer: Transaction) -> None:
    repository = TransactionRepository(session)

    transfer = repository.save(new_transfer)

    # Remove the transfer from the memory of the session, so the next line reads the row of the database.
    session.expire_all()
    assert repository.get_by_id(transfer.id) == transfer


def test_the_repository_changes_a_transaction(session: Session, new_expense: Transaction) -> None:
    repository = TransactionRepository(session)
    expense = repository.save(new_expense)

    repository.update(expense, {"amount": 990, "description": "Lunch"})

    session.expire_all()
    stored = repository.get_by_id(expense.id)
    assert stored is not None
    assert (stored.amount, stored.description) == (990, "Lunch")


def test_the_repository_deletes_a_transaction(session: Session, new_expense: Transaction) -> None:
    repository = TransactionRepository(session)
    expense_id = repository.save(new_expense).id

    repository.delete(new_expense)

    session.expire_all()
    assert repository.get_by_id(expense_id) is None


def test_the_net_change_of_an_account_with_no_transactions_is_zero(session: Session, account: Account) -> None:
    assert TransactionRepository(session).net_change_by_account([account.id]) == {account.id: 0}


def test_an_income_adds_and_an_expense_takes_away(
    session: Session, account: Account, record: Callable[..., Transaction]
) -> None:
    record(account, TransactionKind.INCOME, 5000)
    record(account, TransactionKind.EXPENSE, 2000)
    record(account, TransactionKind.EXPENSE, 250)

    assert TransactionRepository(session).net_change_by_account([account.id]) == {account.id: 2750}


def test_a_transfer_takes_its_amount_from_one_account_and_adds_it_to_the_other(
    session: Session, account: Account, savings: Account, record: Callable[..., Transaction]
) -> None:
    record(account, TransactionKind.TRANSFER, 3000, to=savings)

    changes = TransactionRepository(session).net_change_by_account([account.id, savings.id])

    assert changes == {account.id: -3000, savings.id: 3000}


def test_a_transfer_between_two_currencies_adds_the_counter_amount(
    session: Session, account: Account, dollars: Account, record: Callable[..., Transaction]
) -> None:
    record(account, TransactionKind.TRANSFER, 10000, to=dollars, arrives_as=10800)

    changes = TransactionRepository(session).net_change_by_account([account.id, dollars.id])

    assert changes == {account.id: -10000, dollars.id: 10800}


def test_the_net_change_counts_each_kind_of_transaction_of_an_account(
    session: Session, account: Account, savings: Account, dollars: Account, record: Callable[..., Transaction]
) -> None:
    record(account, TransactionKind.INCOME, 50000)
    record(account, TransactionKind.EXPENSE, 1250)
    record(account, TransactionKind.TRANSFER, 3000, to=savings)
    record(savings, TransactionKind.TRANSFER, 700, to=account)
    record(dollars, TransactionKind.TRANSFER, 10800, to=account, arrives_as=10000)

    changes = TransactionRepository(session).net_change_by_account([account.id])

    assert changes == {account.id: 50000 - 1250 - 3000 + 700 + 10000}


def test_the_net_change_has_only_the_accounts_of_the_list(
    session: Session, account: Account, savings: Account, record: Callable[..., Transaction]
) -> None:
    record(account, TransactionKind.TRANSFER, 3000, to=savings)
    record(savings, TransactionKind.INCOME, 900)

    assert TransactionRepository(session).net_change_by_account([account.id]) == {account.id: -3000}


def test_the_net_change_of_an_unknown_account_is_zero(session: Session) -> None:
    unknown = uuid.uuid4()

    assert TransactionRepository(session).net_change_by_account([unknown]) == {unknown: 0}


def test_the_net_change_of_no_accounts_is_empty(session: Session) -> None:
    assert TransactionRepository(session).net_change_by_account([]) == {}


def test_the_net_change_can_be_larger_than_a_64_bit_integer(
    session: Session, account: Account, record: Callable[..., Transaction]
) -> None:
    largest = 2**63 - 1
    record(account, TransactionKind.INCOME, largest)
    record(account, TransactionKind.INCOME, largest)

    changes = TransactionRepository(session).net_change_by_account([account.id])

    assert changes == {account.id: 2 * largest}
    assert type(changes[account.id]) is int


def test_the_net_changes_of_many_accounts_come_from_one_query(
    session: Session,
    account: Account,
    savings: Account,
    dollars: Account,
    record: Callable[..., Transaction],
    count_queries: Callable[[], int],
) -> None:
    record(account, TransactionKind.INCOME, 5000)
    record(account, TransactionKind.TRANSFER, 3000, to=savings)
    record(dollars, TransactionKind.EXPENSE, 100)
    before = count_queries()

    TransactionRepository(session).net_change_by_account([account.id, savings.id, dollars.id])

    assert count_queries() - before == 1


def test_get_by_id_and_account_gives_the_transaction_of_the_account(
    session: Session, account: Account, new_expense: Transaction
) -> None:
    repository = TransactionRepository(session)
    expense = repository.save(new_expense)

    session.expire_all()
    assert repository.get_by_id_and_account(expense.id, account.id) == expense


def test_get_by_id_and_account_gives_nothing_for_the_transaction_of_a_different_account(
    session: Session, savings: Account, new_expense: Transaction
) -> None:
    repository = TransactionRepository(session)
    expense = repository.save(new_expense)

    # The expense is in the first account, and not in the savings account.
    assert repository.get_by_id_and_account(expense.id, savings.id) is None


def test_get_by_id_and_account_gives_a_transfer_for_each_of_its_two_accounts(
    session: Session, account: Account, savings: Account, new_transfer: Transaction
) -> None:
    repository = TransactionRepository(session)
    transfer = repository.save(new_transfer)

    # A transfer is a transaction of the account that the money leaves, and of its counter account.
    assert repository.get_by_id_and_account(transfer.id, account.id) == transfer
    assert repository.get_by_id_and_account(transfer.id, savings.id) == transfer


def test_get_by_id_and_account_gives_nothing_for_a_transfer_between_two_different_accounts(
    session: Session, dollars: Account, new_transfer: Transaction
) -> None:
    repository = TransactionRepository(session)
    transfer = repository.save(new_transfer)

    assert repository.get_by_id_and_account(transfer.id, dollars.id) is None


def test_get_by_id_and_account_gives_nothing_for_an_id_that_no_transaction_has(
    session: Session, account: Account
) -> None:
    assert TransactionRepository(session).get_by_id_and_account(uuid.uuid4(), account.id) is None
