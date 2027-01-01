import datetime
import uuid
from collections.abc import Callable, Collection
from typing import Any

import pytest
from sqlmodel import Session

from app.models.account import Account, AccountMember, AccountRole
from app.models.category import Category, CategoryKind
from app.models.transaction import Transaction, TransactionKind, TransactionQuery
from app.models.user import User
from app.repositories.transaction import ListedTransaction, TransactionRepository

EXPENSE = TransactionKind.EXPENSE
INCOME = TransactionKind.INCOME
TRANSFER = TransactionKind.TRANSFER
EACH_ROLE = frozenset(AccountRole)


def list_rows(
    session: Session, user: User, roles: Collection[AccountRole] = EACH_ROLE, **values: Any
) -> tuple[list[ListedTransaction], int]:
    """Give a page of the list of the person, and the number of all the transactions that match.

    The values are the filters and the page, with the names that a client uses, for example `to`.
    """
    return TransactionRepository(session).list_for_user(user.id, roles, TransactionQuery.model_validate(values))


def list_of(
    session: Session, user: User, roles: Collection[AccountRole] = EACH_ROLE, **values: Any
) -> list[Transaction]:
    """Give the transactions of a page of the list of the person, in the order of the list."""
    rows, _ = list_rows(session, user, roles, **values)
    return [row.transaction for row in rows]


def day(number: int) -> datetime.date:
    """Give a day of January 2027."""
    return datetime.date(2027, 1, number)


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


def test_the_list_has_the_transactions_of_each_account_of_the_person_from_the_newest(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    record: Callable[..., Transaction],
) -> None:
    oldest = record(account_of_ada, EXPENSE, 100, on=day(3))
    newest = record(account_of_ada, INCOME, 200, on=day(20))
    middle = record(savings_of_ada, EXPENSE, 300, on=day(10))

    rows, total = list_rows(session, stored_ada)

    assert [row.transaction for row in rows] == [newest, middle, oldest]
    assert total == 3


def test_the_list_of_a_person_with_no_accounts_is_empty(
    session: Session, stored_grace: User, account_of_ada: Account, record: Callable[..., Transaction]
) -> None:
    record(account_of_ada, EXPENSE, 100)

    assert list_rows(session, stored_grace) == ([], 0)


def test_the_list_has_no_transaction_of_an_account_of_a_different_person(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    savings: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    record: Callable[..., Transaction],
) -> None:
    add_member(savings, stored_grace, AccountRole.OWNER)
    of_ada = record(account_of_ada, EXPENSE, 100)
    of_grace = record(savings, EXPENSE, 200)

    assert list_rows(session, stored_ada) == ([ListedTransaction(of_ada, account_of_ada, None, None, None, None)], 1)
    assert list_of(session, stored_grace) == [of_grace]


@pytest.mark.parametrize("role", AccountRole)
def test_the_list_has_the_transactions_of_a_shared_account_for_a_member_with_one_of_the_roles(
    session: Session,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    record: Callable[..., Transaction],
    role: AccountRole,
) -> None:
    add_member(account_of_ada, stored_grace, role)
    shared = record(account_of_ada, EXPENSE, 100)

    assert list_of(session, stored_grace, roles=[role]) == [shared]


def test_the_list_has_no_transaction_of_an_account_where_the_role_of_the_person_is_not_one_of_the_roles(
    session: Session,
    stored_grace: User,
    account_of_ada: Account,
    savings: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    record: Callable[..., Transaction],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.READER)
    add_member(savings, stored_grace, AccountRole.OWNER)
    record(account_of_ada, EXPENSE, 100)
    as_owner = record(savings, EXPENSE, 200)
    # The person is a reader of the account that sends this transfer, and the owner of the one that receives it.
    received = record(account_of_ada, TRANSFER, 300, to=savings)

    rows, total = list_rows(session, stored_grace, roles=[AccountRole.OWNER, AccountRole.WRITER])

    assert {row.transaction.id for row in rows} == {as_owner.id, received.id}
    assert total == 2
    assert list_rows(session, stored_grace, roles=[]) == ([], 0)


def test_a_transfer_between_two_accounts_of_the_person_is_in_the_list_one_time(
    session: Session, stored_ada: User, transfer_of_ada: Transaction
) -> None:
    rows, total = list_rows(session, stored_ada)

    assert [row.transaction for row in rows] == [transfer_of_ada]
    assert total == 1


def test_a_transfer_is_in_the_list_of_a_person_who_sees_only_one_of_its_two_accounts(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    savings: Account,
    dollars: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    record: Callable[..., Transaction],
) -> None:
    add_member(savings, stored_grace, AccountRole.OWNER)
    sent = record(account_of_ada, TRANSFER, 5000, to=savings, on=day(2))
    received = record(savings, TRANSFER, 700, to=account_of_ada, on=day(1))
    # Ada sees no account of this transfer.
    record(savings, TRANSFER, 900, to=dollars)

    assert list_of(session, stored_ada) == [sent, received]


def test_a_row_of_the_list_has_the_two_accounts_of_a_transfer_and_the_role_of_the_person_in_the_second(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    savings: Account,
    dollars: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    record: Callable[..., Transaction],
) -> None:
    add_member(savings, stored_ada, AccountRole.READER)
    add_member(dollars, stored_grace, AccountRole.OWNER)
    to_savings = record(account_of_ada, TRANSFER, 5000, to=savings, on=day(3))
    to_a_stranger = record(account_of_ada, TRANSFER, 5000, to=dollars, arrives_as=5400, on=day(2))
    from_a_stranger = record(dollars, TRANSFER, 5400, to=account_of_ada, arrives_as=5000, on=day(1))

    rows, _ = list_rows(session, stored_ada)

    assert rows == [
        ListedTransaction(to_savings, account_of_ada, savings, AccountRole.READER, None, None),
        # The row has the counter account, also when the person is not a member of it. It has no role then.
        ListedTransaction(to_a_stranger, account_of_ada, dollars, None, None, None),
        ListedTransaction(from_a_stranger, dollars, account_of_ada, AccountRole.OWNER, None, None),
    ]
    assert [type(row.counter_role) for row in rows] == [AccountRole, type(None), AccountRole]


def test_a_row_of_the_list_has_the_category_and_the_name_of_its_parent(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
    record: Callable[..., Transaction],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    groceries = add_child(food, "Groceries")
    in_the_child = record(account_of_ada, EXPENSE, 100, category=groceries, on=day(3))
    in_the_top = record(account_of_ada, EXPENSE, 200, category=food, on=day(2))
    with_no_category = record(account_of_ada, EXPENSE, 300, on=day(1))

    rows, _ = list_rows(session, stored_ada)

    assert rows == [
        ListedTransaction(in_the_child, account_of_ada, None, None, groceries, "Food"),
        ListedTransaction(in_the_top, account_of_ada, None, None, food, None),
        ListedTransaction(with_no_category, account_of_ada, None, None, None, None),
    ]


def test_a_row_of_the_list_has_the_category_of_a_different_member(
    session: Session,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    add_category: Callable[[User, str, CategoryKind], Category],
    record: Callable[..., Transaction],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.READER)
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    lunch = record(account_of_ada, EXPENSE, 100, category=food)

    rows, _ = list_rows(session, stored_grace)

    assert rows == [ListedTransaction(lunch, account_of_ada, None, None, food, None)]


def test_transactions_of_one_day_are_in_the_order_of_their_recording_from_the_newest(
    session: Session, stored_ada: User, account_of_ada: Account, record: Callable[..., Transaction]
) -> None:
    morning = datetime.datetime(2027, 1, 20, 9, 0, tzinfo=datetime.UTC)
    of_one_day = [record(account_of_ada, EXPENSE, amount, on=day(15)) for amount in (100, 200, 300)]
    # The order of the recording is the opposite of the order of the IDs. So the IDs cannot give the
    # correct order by chance.
    from_the_newest = sorted(of_one_day, key=lambda transaction: transaction.id)
    for hours, transaction in enumerate(reversed(from_the_newest)):
        transaction.created_at = morning + datetime.timedelta(hours=hours)
    # The day comes first: this one is the newest of the recordings, with an older day.
    older_day = record(account_of_ada, EXPENSE, 400, on=day(14))
    session.flush()

    assert list_of(session, stored_ada) == [*from_the_newest, older_day]


def test_the_account_filter_gives_the_transactions_of_one_account(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    dollars_of_ada: Account,
    record: Callable[..., Transaction],
) -> None:
    expense = record(account_of_ada, EXPENSE, 100, on=day(4))
    record(savings_of_ada, EXPENSE, 200)
    # A transfer is a transaction of the account that the money leaves, and of its counter account.
    sent = record(account_of_ada, TRANSFER, 300, to=savings_of_ada, on=day(3))
    received = record(dollars_of_ada, TRANSFER, 400, to=account_of_ada, arrives_as=350, on=day(2))
    record(savings_of_ada, TRANSFER, 500, to=dollars_of_ada, arrives_as=540)

    rows, total = list_rows(session, stored_ada, account_id=account_of_ada.id)

    assert [row.transaction for row in rows] == [expense, sent, received]
    assert total == 3


def test_the_account_filter_gives_nothing_for_an_account_that_the_person_cannot_see(
    session: Session, stored_grace: User, account_of_ada: Account, record: Callable[..., Transaction]
) -> None:
    record(account_of_ada, EXPENSE, 100)

    assert list_rows(session, stored_grace, account_id=account_of_ada.id) == ([], 0)


@pytest.mark.parametrize("kind", TransactionKind)
def test_the_kind_filter_gives_the_transactions_of_one_kind(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    record: Callable[..., Transaction],
    kind: TransactionKind,
) -> None:
    of_each_kind = {
        EXPENSE: record(account_of_ada, EXPENSE, 100),
        INCOME: record(account_of_ada, INCOME, 200),
        TRANSFER: record(account_of_ada, TRANSFER, 300, to=savings_of_ada),
    }

    assert list_rows(session, stored_ada, kind=kind) == (
        [
            ListedTransaction(
                of_each_kind[kind],
                account_of_ada,
                savings_of_ada if kind == TRANSFER else None,
                AccountRole.OWNER if kind == TRANSFER else None,
                None,
                None,
            )
        ],
        1,
    )


def test_the_category_filter_with_a_child_gives_only_the_transactions_of_the_child(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
    record: Callable[..., Transaction],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    groceries = add_child(food, "Groceries")
    restaurants = add_child(food, "Restaurants")
    market = record(account_of_ada, EXPENSE, 100, category=groceries)
    record(account_of_ada, EXPENSE, 200, category=restaurants)
    record(account_of_ada, EXPENSE, 300, category=food)
    record(account_of_ada, EXPENSE, 400)

    assert list_of(session, stored_ada, category_id=groceries.id) == [market]


def test_the_category_filter_with_a_top_category_gives_the_transactions_of_its_children_too(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
    record: Callable[..., Transaction],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    home = add_category(stored_ada, "Home", CategoryKind.EXPENSE)
    market = record(account_of_ada, EXPENSE, 100, category=add_child(food, "Groceries"), on=day(4))
    dinner = record(savings_of_ada, EXPENSE, 200, category=add_child(food, "Restaurants"), on=day(3))
    snack = record(account_of_ada, EXPENSE, 300, category=food, on=day(2))
    record(account_of_ada, EXPENSE, 400, category=home)
    record(account_of_ada, EXPENSE, 500, category=add_child(home, "Rent"))
    record(account_of_ada, EXPENSE, 600)
    record(account_of_ada, TRANSFER, 700, to=savings_of_ada)

    rows, total = list_rows(session, stored_ada, category_id=food.id)

    assert [row.transaction for row in rows] == [market, dinner, snack]
    assert total == 3


def test_the_category_filter_gives_nothing_for_an_id_that_no_category_has(
    session: Session, stored_ada: User, account_of_ada: Account, record: Callable[..., Transaction]
) -> None:
    record(account_of_ada, EXPENSE, 100)

    assert list_rows(session, stored_ada, category_id=uuid.uuid4()) == ([], 0)


@pytest.mark.parametrize(
    ("dates", "days"),
    [
        ({"from": "2027-01-10"}, [20, 11, 10]),
        ({"to": "2027-01-10"}, [10, 9, 1]),
        ({"from": "2027-01-10", "to": "2027-01-11"}, [11, 10]),
        ({"from": "2027-01-10", "to": "2027-01-10"}, [10]),
        ({"from": "2027-01-12", "to": "2027-01-19"}, []),
        # The first day is after the last day.
        ({"from": "2027-01-11", "to": "2027-01-10"}, []),
    ],
)
def test_the_date_filters_give_the_transactions_from_the_first_day_to_the_last_day_with_the_two_days(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    record: Callable[..., Transaction],
    dates: dict[str, Any],
    days: list[int],
) -> None:
    for number in (1, 9, 10, 11, 20):
        record(account_of_ada, EXPENSE, 100, on=day(number))

    rows, total = list_rows(session, stored_ada, **dates)

    assert [row.transaction.date for row in rows] == [day(number) for number in days]
    assert total == len(days)


@pytest.mark.parametrize(
    ("limits", "amounts"),
    [
        ({"min_amount": 200}, [200, 201, 5000]),
        ({"max_amount": 200}, [1, 199, 200]),
        ({"min_amount": 200, "max_amount": 201}, [200, 201]),
        ({"min_amount": 200, "max_amount": 200}, [200]),
        ({"min_amount": 0}, [1, 199, 200, 201, 5000]),
        ({"min_amount": 202, "max_amount": 4999}, []),
        # The smallest amount is more than the largest amount.
        ({"min_amount": 201, "max_amount": 200}, []),
    ],
)
def test_the_amount_filters_give_the_transactions_from_the_smallest_to_the_largest_amount_with_the_two_amounts(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    record: Callable[..., Transaction],
    limits: dict[str, Any],
    amounts: list[int],
) -> None:
    for amount in (1, 199, 200, 201, 5000):
        record(account_of_ada, EXPENSE, amount)

    rows, total = list_rows(session, stored_ada, **limits)

    assert sorted(row.transaction.amount for row in rows) == amounts
    assert total == len(amounts)


def test_the_amount_filters_compare_the_amount_that_leaves_the_account_of_a_transfer(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    dollars_of_ada: Account,
    record: Callable[..., Transaction],
) -> None:
    transfer = record(account_of_ada, TRANSFER, 5000, to=dollars_of_ada, arrives_as=5400)

    assert list_of(session, stored_ada, min_amount=5000, max_amount=5000) == [transfer]
    assert list_of(session, stored_ada, min_amount=5400) == []


@pytest.mark.parametrize("q", ["market", "MARKET", "Market", "arke", "farmers market", "f", "T"])
def test_the_search_finds_a_text_in_the_description_and_ignores_the_case_of_the_letters(
    session: Session, stored_ada: User, account_of_ada: Account, record: Callable[..., Transaction], q: str
) -> None:
    found = record(account_of_ada, EXPENSE, 100, description="Farmers Market")
    record(account_of_ada, EXPENSE, 200, description="Bus")
    record(account_of_ada, EXPENSE, 300)

    assert list_rows(session, stored_ada, q=q) == (
        [ListedTransaction(found, account_of_ada, None, None, None, None)],
        1,
    )


@pytest.mark.parametrize("q", ["markets", "farmersmarket", "market farmers", "Everyday"])
def test_the_search_finds_nothing_for_a_text_that_no_description_has(
    session: Session, stored_ada: User, account_of_ada: Account, record: Callable[..., Transaction], q: str
) -> None:
    # The name of the account is "Everyday". The search reads only the description.
    record(account_of_ada, EXPENSE, 100, description="Farmers Market")
    record(account_of_ada, EXPENSE, 300)

    assert list_rows(session, stored_ada, q=q) == ([], 0)


@pytest.mark.parametrize(
    ("q", "description"), [("%", "50% off"), ("_", "snake_case"), ("/", "either/or"), ("\\", "a\\b")]
)
def test_the_search_reads_each_character_of_the_text_as_it_is(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    record: Callable[..., Transaction],
    q: str,
    description: str,
) -> None:
    # In a pattern of the database, `%` and `_` match each text. Here they are plain characters.
    found = record(account_of_ada, EXPENSE, 100, description=description)
    record(account_of_ada, EXPENSE, 200, description="Farmers Market")

    assert list_of(session, stored_ada, q=q) == [found]


def test_two_filters_together_give_the_transactions_that_match_the_two(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
    record: Callable[..., Transaction],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    both = record(account_of_ada, EXPENSE, 100, description="Market", category=food, on=day(10))
    record(account_of_ada, INCOME, 100, description="Market refund", on=day(10))
    record(account_of_ada, EXPENSE, 100, description="Bus", category=food, on=day(10))
    record(savings_of_ada, EXPENSE, 100, description="Market", category=food, on=day(10))
    record(account_of_ada, EXPENSE, 900, description="Market", category=food, on=day(10))
    record(account_of_ada, EXPENSE, 100, description="Market", category=food, on=day(20))
    record(account_of_ada, EXPENSE, 100, description="Market", on=day(10))

    assert list_of(session, stored_ada, kind="expense", q="market") != [both]
    rows, total = list_rows(
        session,
        stored_ada,
        account_id=account_of_ada.id,
        kind="expense",
        category_id=food.id,
        to="2027-01-15",
        max_amount=500,
        q="market",
    )

    assert [row.transaction for row in rows] == [both]
    assert total == 1


def test_the_pages_of_the_list_have_each_transaction_one_time(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    record: Callable[..., Transaction],
) -> None:
    moment = datetime.datetime(2027, 1, 20, 9, 0, tzinfo=datetime.UTC)
    recorded = [record(account_of_ada, EXPENSE, 100 + number, on=day(1 + number // 3)) for number in range(8)]
    recorded += [record(account_of_ada, TRANSFER, 200 + number, to=savings_of_ada, on=day(2)) for number in range(3)]
    # Some transactions have the same day and the same time of recording. Their order must not change
    # from one page to the next.
    for transaction in recorded[:6]:
        transaction.created_at = moment
    session.flush()

    pages = [list_rows(session, stored_ada, limit=4, offset=offset) for offset in (0, 4, 8, 12)]

    assert [len(rows) for rows, _ in pages] == [4, 4, 3, 0]
    assert [total for _, total in pages] == [11, 11, 11, 11]
    in_the_pages = [row.transaction for rows, _ in pages for row in rows]
    assert in_the_pages == list_of(session, stored_ada)
    assert sorted(transaction.amount for transaction in in_the_pages) == sorted(each.amount for each in recorded)


def test_the_total_counts_the_transactions_that_match_the_filters_and_not_only_the_page(
    session: Session, stored_ada: User, account_of_ada: Account, record: Callable[..., Transaction]
) -> None:
    for amount in (100, 200, 300):
        record(account_of_ada, EXPENSE, amount)
    record(account_of_ada, INCOME, 400)

    rows, total = list_rows(session, stored_ada, kind="expense", limit=2)

    assert (len(rows), total) == (2, 3)


def test_the_largest_offset_gives_an_empty_page_and_the_total(
    session: Session, stored_ada: User, account_of_ada: Account, record: Callable[..., Transaction]
) -> None:
    record(account_of_ada, EXPENSE, 100)

    assert list_rows(session, stored_ada, offset=2**63 - 1) == ([], 1)


def test_the_list_needs_the_same_number_of_queries_for_many_accounts_and_many_transactions(
    session: Session,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    dollars_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
    record: Callable[..., Transaction],
    count_queries: Callable[[], int],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    for number, category in enumerate([food, add_child(food, "Groceries"), add_child(food, "Restaurants"), None]):
        record(account_of_ada, EXPENSE, 100 + number, category=category)
        record(savings_of_ada, EXPENSE, 200 + number, category=category)
        record(account_of_ada, TRANSFER, 300 + number, to=dollars_of_ada, arrives_as=330)
    before = count_queries()

    rows, total = list_rows(session, stored_ada)
    # Read a value of each row of the other tables. A row that is not complete needs one more query.
    names = [
        (row.account.name, row.counter_account and row.counter_account.name, row.category and row.category.name)
        for row in rows
    ]

    # One query gives the page, and one query counts.
    assert count_queries() - before == 2
    assert (len(names), total) == (12, 12)
