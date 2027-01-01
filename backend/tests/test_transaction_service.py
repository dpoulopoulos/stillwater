import datetime
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.exceptions import (
    AccountActionForbiddenError,
    AccountNotFoundError,
    TransactionCategoryKindMismatchError,
    TransactionCategoryNotOwnError,
    TransactionCounterAmountError,
    TransactionNotFoundError,
    TransferAccountForbiddenError,
    TransferCategoryError,
    TransferCounterAccountNotFoundError,
    TransferCounterAmountNotAllowedError,
    TransferCounterAmountRequiredError,
    TransferSameAccountError,
)
from app.models.account import Account, AccountMember, AccountRole
from app.models.category import Category, CategoryKind
from app.models.transaction import (
    Transaction,
    TransactionCategoryPublic,
    TransactionCreate,
    TransactionKind,
    TransactionPage,
    TransactionQuery,
    TransactionUpdate,
)
from app.models.user import User
from app.services.account import AccountService
from app.services.transaction import TransactionService

DAY = datetime.date(2027, 1, 15)


def new_transaction(
    kind: TransactionKind = TransactionKind.EXPENSE,
    amount: int = 1250,
    description: str | None = None,
    category: Category | None = None,
) -> TransactionCreate:
    """Give the values of a new transaction, as a client sends them."""
    return TransactionCreate(
        kind=kind.value,
        amount=amount,
        date=DAY,
        description=description,
        category_id=None if category is None else category.id,
    )


def new_transfer_to(counter: Account, amount: int = 5000, arrives_as: int | None = None) -> TransactionCreate:
    """Give the values of a new transfer to the counter account, as a client sends them."""
    return TransactionCreate(
        kind="transfer", amount=amount, date=DAY, counter_account_id=counter.id, counter_amount=arrives_as
    )


def query_of(**values: Any) -> TransactionQuery:
    """Give the filters and the page of a list, as a client sends them, for example with `to`."""
    return TransactionQuery.model_validate(values)


def rows_of(session: Session, account: Account) -> list[Transaction]:
    """Give each transaction of the account, as the database has it, in the order of the amounts."""
    session.expire_all()
    statement = select(Transaction).where(Transaction.account_id == account.id).order_by(col(Transaction.amount))
    return list(session.exec(statement).all())


def amounts_of(session: Session, account: Account) -> list[int]:
    """Give the amount of each transaction of the account, as the database has it, from the smallest."""
    return [row.amount for row in rows_of(session, account)]


@pytest.mark.parametrize("kind", [TransactionKind.EXPENSE, TransactionKind.INCOME])
def test_create_records_an_expense_and_an_income(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    kind: TransactionKind,
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(kind, description="Lunch"))

    (row,) = rows_of(session, account_of_ada)
    assert (row.id, row.kind, row.amount, row.date, row.description) == (created.id, kind, 1250, DAY, "Lunch")
    assert (row.category_id, row.counter_account_id, row.counter_amount) == (None, None, None)


def test_create_gives_the_transaction_as_the_client_sees_it(
    transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(description="Lunch"))

    assert isinstance(created.id, uuid.UUID)
    assert (created.account_id, created.kind, created.amount) == (account_of_ada.id, TransactionKind.EXPENSE, 1250)
    assert (created.date, created.description, created.category) == (DAY, "Lunch", None)
    assert datetime.datetime.now(datetime.UTC) - created.created_at < datetime.timedelta(minutes=1)


def test_the_answer_has_the_currency_of_the_account(
    session: Session, transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    account_of_ada.currency = "JPY"
    session.flush()

    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    assert created.currency == "JPY"
    assert transaction_service.get(stored_ada, account_of_ada.id, created.id).currency == "JPY"


def test_the_person_who_asks_is_the_person_who_recorded_the_transaction(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.WRITER)

    of_ada = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(amount=100))
    of_grace = transaction_service.create(stored_grace, account_of_ada.id, new_transaction(amount=200))

    assert (of_ada.created_by, of_grace.created_by) == (stored_ada.id, stored_grace.id)
    assert [row.created_by for row in rows_of(session, account_of_ada)] == [stored_ada.id, stored_grace.id]


def test_create_with_a_top_category_gives_the_name_of_the_category(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)

    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(category=food))

    assert created.category == TransactionCategoryPublic(id=food.id, name="Food", parent_name=None)
    assert [row.category_id for row in rows_of(session, account_of_ada)] == [food.id]


def test_create_with_a_child_category_gives_the_name_of_its_parent_too(
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    groceries = add_child(add_category(stored_ada, "Food", CategoryKind.EXPENSE), "Groceries")

    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(category=groceries))

    assert created.category == TransactionCategoryPublic(id=groceries.id, name="Groceries", parent_name="Food")


def test_create_records_an_income_with_an_income_category(
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    salary = add_category(stored_ada, "Salary", CategoryKind.INCOME)

    created = transaction_service.create(
        stored_ada, account_of_ada.id, new_transaction(TransactionKind.INCOME, category=salary)
    )

    assert (created.kind, created.category) == (
        TransactionKind.INCOME,
        TransactionCategoryPublic(id=salary.id, name="Salary", parent_name=None),
    )


def test_the_service_commits_the_new_transaction(
    session: Session, transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    # A rollback removes only the changes after the last commit.
    session.rollback()
    assert session.exec(select(Transaction).where(Transaction.id == created.id)).one().amount == 1250


@pytest.mark.parametrize("role", [AccountRole.WRITER, AccountRole.OWNER])
def test_a_member_with_the_right_to_write_can_record_a_transaction(
    session: Session,
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account_of_ada, stored_grace, role)

    transaction_service.create(stored_grace, account_of_ada.id, new_transaction())

    assert amounts_of(session, account_of_ada) == [1250]


def test_create_refuses_a_reader(
    session: Session,
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.READER)

    with pytest.raises(AccountActionForbiddenError):
        transaction_service.create(stored_grace, account_of_ada.id, new_transaction())

    assert amounts_of(session, account_of_ada) == []


def test_create_refuses_a_person_who_is_not_a_member(
    session: Session, transaction_service: TransactionService, stored_grace: User, account_of_ada: Account
) -> None:
    with pytest.raises(AccountNotFoundError):
        transaction_service.create(stored_grace, account_of_ada.id, new_transaction())

    assert amounts_of(session, account_of_ada) == []


def test_create_refuses_an_account_that_does_not_exist(
    transaction_service: TransactionService, stored_ada: User
) -> None:
    with pytest.raises(AccountNotFoundError):
        transaction_service.create(stored_ada, uuid.uuid4(), new_transaction())


def test_create_refuses_a_category_that_does_not_exist(
    session: Session, transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    with pytest.raises(TransactionCategoryNotOwnError):
        transaction_service.create(
            stored_ada,
            account_of_ada.id,
            TransactionCreate(kind="expense", amount=1250, date=DAY, category_id=uuid.uuid4()),
        )

    assert amounts_of(session, account_of_ada) == []


def test_create_refuses_a_category_of_a_different_member(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.WRITER)
    of_grace = add_category(stored_grace, "Food", CategoryKind.EXPENSE)

    # The same error as for a category that does not exist, so a person learns nothing.
    with pytest.raises(TransactionCategoryNotOwnError):
        transaction_service.create(stored_ada, account_of_ada.id, new_transaction(category=of_grace))

    assert amounts_of(session, account_of_ada) == []


@pytest.mark.parametrize(
    ("kind", "kind_of_category"),
    [(TransactionKind.EXPENSE, CategoryKind.INCOME), (TransactionKind.INCOME, CategoryKind.EXPENSE)],
)
def test_create_refuses_a_category_with_a_different_kind_than_the_transaction(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
    kind: TransactionKind,
    kind_of_category: CategoryKind,
) -> None:
    category = add_category(stored_ada, "Refunds", kind_of_category)

    with pytest.raises(TransactionCategoryKindMismatchError):
        transaction_service.create(stored_ada, account_of_ada.id, new_transaction(kind, category=category))

    assert amounts_of(session, account_of_ada) == []


def test_a_person_with_no_right_to_write_learns_nothing_about_a_category(
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    of_ada = add_category(stored_ada, "Food", CategoryKind.EXPENSE)

    # The check of the account comes before the check of the category.
    with pytest.raises(AccountNotFoundError):
        transaction_service.create(stored_grace, account_of_ada.id, new_transaction(category=of_ada))


def test_create_refuses_a_category_that_a_parallel_request_removed(
    session: Session,
    transaction_service: TransactionService,
    transaction_service_with_removed_category: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
) -> None:
    # The commit of this transaction makes the rows of the user and of the account final.
    transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    # The search of this service finds the category, and then the database has no row for it.
    with pytest.raises(TransactionCategoryNotOwnError):
        transaction_service_with_removed_category.create(
            stored_ada,
            account_of_ada.id,
            TransactionCreate(kind="expense", amount=500, date=DAY, category_id=uuid.uuid4()),
        )

    assert amounts_of(session, account_of_ada) == [1250]
    # The session is not broken, so the service works after the refusal.
    transaction_service.create(stored_ada, account_of_ada.id, new_transaction(amount=990))
    assert amounts_of(session, account_of_ada) == [990, 1250]


def test_create_does_not_hide_a_refusal_of_the_database_with_a_different_cause(
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    # The commit of this transaction makes the rows of the user, the account and the category final.
    transaction_service.create(stored_ada, account_of_ada.id, new_transaction())
    # These values did not go through the checks of the model. The database refuses the long description.
    too_long = TransactionCreate.model_construct(
        kind=TransactionKind.EXPENSE, amount=500, date=DAY, description="a" * 201, category_id=food.id
    )

    with pytest.raises(IntegrityError, match="ck_transaction_description_length"):
        transaction_service.create(stored_ada, account_of_ada.id, too_long)


@pytest.mark.parametrize("role", AccountRole)
def test_get_gives_the_transaction_to_a_member_with_each_role(
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account_of_ada, stored_grace, role)
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(description="Lunch"))

    assert transaction_service.get(stored_grace, account_of_ada.id, created.id) == created


def test_a_second_member_sees_the_category_of_the_member_who_recorded_the_transaction(
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.READER)
    groceries = add_child(add_category(stored_ada, "Food", CategoryKind.EXPENSE), "Groceries")
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(category=groceries))

    for_grace = transaction_service.get(stored_grace, account_of_ada.id, created.id)

    assert for_grace.category == TransactionCategoryPublic(id=groceries.id, name="Groceries", parent_name="Food")


def test_after_the_delete_of_its_category_a_transaction_has_no_category(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(category=food))

    session.delete(food)
    session.commit()

    assert transaction_service.get(stored_ada, account_of_ada.id, created.id).category is None


def test_get_gives_no_category_when_a_parallel_request_deleted_it_after_the_read_of_the_transaction(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(category=food))
    in_memory = session.get(Transaction, created.id)
    assert in_memory is not None
    assert in_memory.category_id == food.id

    # The session does not read the transaction again, so its row in the memory keeps the ID of the
    # category. This is what a request has when a parallel request deletes the category after its read.
    session.execute(delete(Category).where(col(Category.id) == food.id))

    assert transaction_service.get(stored_ada, account_of_ada.id, created.id).category is None


def test_get_refuses_a_person_who_is_not_a_member(
    transaction_service: TransactionService, stored_ada: User, stored_grace: User, account_of_ada: Account
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    with pytest.raises(AccountNotFoundError):
        transaction_service.get(stored_grace, account_of_ada.id, created.id)


def test_get_refuses_a_transaction_that_does_not_exist(
    transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    with pytest.raises(TransactionNotFoundError):
        transaction_service.get(stored_ada, account_of_ada.id, uuid.uuid4())


def test_the_service_refuses_a_transaction_of_a_different_account_of_the_person(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    savings: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(savings, stored_ada, AccountRole.OWNER)
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    # The path of the request has the wrong account.
    with pytest.raises(TransactionNotFoundError):
        transaction_service.get(stored_ada, savings.id, created.id)
    with pytest.raises(TransactionNotFoundError):
        transaction_service.update(stored_ada, savings.id, created.id, TransactionUpdate(amount=1))
    with pytest.raises(TransactionNotFoundError):
        transaction_service.delete(stored_ada, savings.id, created.id)

    assert amounts_of(session, account_of_ada) == [1250]


def test_update_changes_each_value_that_the_change_has(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    leisure = add_category(stored_ada, "Leisure", CategoryKind.EXPENSE)
    created = transaction_service.create(
        stored_ada, account_of_ada.id, new_transaction(description="Lunch", category=food)
    )
    next_day = datetime.date(2027, 1, 16)

    changed = transaction_service.update(
        stored_ada,
        account_of_ada.id,
        created.id,
        TransactionUpdate(amount=990, date=next_day, description="Cinema", category_id=leisure.id),
    )

    assert (changed.amount, changed.date, changed.description) == (990, next_day, "Cinema")
    assert changed.category == TransactionCategoryPublic(id=leisure.id, name="Leisure", parent_name=None)
    (row,) = rows_of(session, account_of_ada)
    assert (row.amount, row.date, row.description, row.category_id) == (990, next_day, "Cinema", leisure.id)


def test_update_keeps_each_value_that_the_change_does_not_have(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    created = transaction_service.create(
        stored_ada, account_of_ada.id, new_transaction(description="Lunch", category=food)
    )

    changed = transaction_service.update(stored_ada, account_of_ada.id, created.id, TransactionUpdate(amount=990))

    assert changed == created.model_copy(update={"amount": 990})
    (row,) = rows_of(session, account_of_ada)
    assert (row.amount, row.date, row.description, row.category_id) == (990, DAY, "Lunch", food.id)


def test_update_with_no_values_changes_nothing(
    transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(description="Lunch"))

    assert transaction_service.update(stored_ada, account_of_ada.id, created.id, TransactionUpdate()) == created


def test_update_with_null_removes_the_description_and_the_category(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    created = transaction_service.create(
        stored_ada, account_of_ada.id, new_transaction(description="Lunch", category=food)
    )

    changed = transaction_service.update(
        stored_ada, account_of_ada.id, created.id, TransactionUpdate(description=None, category_id=None)
    )

    assert (changed.description, changed.category) == (None, None)
    (row,) = rows_of(session, account_of_ada)
    assert (row.amount, row.description, row.category_id) == (1250, None, None)


def test_update_does_not_change_the_kind_the_account_and_the_person_who_recorded_the_transaction(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.WRITER)
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    changed = transaction_service.update(stored_grace, account_of_ada.id, created.id, TransactionUpdate(amount=990))

    assert (changed.kind, changed.account_id, changed.created_by, changed.created_at) == (
        TransactionKind.EXPENSE,
        account_of_ada.id,
        stored_ada.id,
        created.created_at,
    )


def test_the_service_commits_the_change(
    session: Session, transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    transaction_service.update(stored_ada, account_of_ada.id, created.id, TransactionUpdate(amount=990))

    # A rollback removes only the changes after the last commit.
    session.rollback()
    assert amounts_of(session, account_of_ada) == [990]


def test_a_writer_can_change_a_transaction_of_a_different_member_and_keep_its_category(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.WRITER)
    of_ada = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(category=of_ada))

    without_the_field = transaction_service.update(
        stored_grace, account_of_ada.id, created.id, TransactionUpdate(amount=990)
    )
    # A form sends each field, also the ones that did not change.
    with_the_same_id = transaction_service.update(
        stored_grace, account_of_ada.id, created.id, TransactionUpdate(amount=880, category_id=of_ada.id)
    )

    assert without_the_field.category == with_the_same_id.category == created.category
    assert [(row.amount, row.category_id) for row in rows_of(session, account_of_ada)] == [(880, of_ada.id)]


def test_a_writer_can_remove_the_category_of_a_different_member_or_set_one_of_their_own(
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.WRITER)
    of_ada = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    of_grace = add_category(stored_grace, "Eating", CategoryKind.EXPENSE)
    first = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(category=of_ada))
    second = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(category=of_ada))

    removed = transaction_service.update(stored_grace, account_of_ada.id, first.id, TransactionUpdate(category_id=None))
    own = transaction_service.update(
        stored_grace, account_of_ada.id, second.id, TransactionUpdate(category_id=of_grace.id)
    )

    assert removed.category is None
    assert own.category == TransactionCategoryPublic(id=of_grace.id, name="Eating", parent_name=None)


def test_a_writer_cannot_set_a_different_category_of_a_different_member(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.WRITER)
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    leisure = add_category(stored_ada, "Leisure", CategoryKind.EXPENSE)
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(category=food))

    # The writer can keep the category that the transaction has, but not take a second one of that member.
    with pytest.raises(TransactionCategoryNotOwnError):
        transaction_service.update(
            stored_grace, account_of_ada.id, created.id, TransactionUpdate(category_id=leisure.id)
        )

    assert [row.category_id for row in rows_of(session, account_of_ada)] == [food.id]


def test_update_refuses_a_category_that_does_not_exist(
    session: Session, transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    with pytest.raises(TransactionCategoryNotOwnError):
        transaction_service.update(
            stored_ada, account_of_ada.id, created.id, TransactionUpdate(amount=990, category_id=uuid.uuid4())
        )

    # The amount of the refused change is not there.
    assert [(row.amount, row.category_id) for row in rows_of(session, account_of_ada)] == [(1250, None)]


def test_update_refuses_a_category_with_a_different_kind_than_the_transaction(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    salary = add_category(stored_ada, "Salary", CategoryKind.INCOME)
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    with pytest.raises(TransactionCategoryKindMismatchError):
        transaction_service.update(stored_ada, account_of_ada.id, created.id, TransactionUpdate(category_id=salary.id))

    assert [row.category_id for row in rows_of(session, account_of_ada)] == [None]


def test_update_refuses_a_category_that_a_parallel_request_removed(
    session: Session,
    transaction_service: TransactionService,
    transaction_service_with_removed_category: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    # The search of this service finds the category, and then the database has no row for it.
    with pytest.raises(TransactionCategoryNotOwnError):
        transaction_service_with_removed_category.update(
            stored_ada, account_of_ada.id, created.id, TransactionUpdate(amount=990, category_id=uuid.uuid4())
        )

    assert [(row.amount, row.category_id) for row in rows_of(session, account_of_ada)] == [(1250, None)]
    # The session is not broken, so the service works after the refusal.
    assert (
        transaction_service.update(stored_ada, account_of_ada.id, created.id, TransactionUpdate(amount=990)).amount
        == 990
    )


def test_update_does_not_hide_a_refusal_of_the_database_with_a_different_cause(
    transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())
    # This value did not go through the checks of the model. The database refuses the amount.
    negative = TransactionUpdate.model_construct(amount=-5)
    negative.__pydantic_fields_set__ = {"amount"}

    with pytest.raises(IntegrityError, match="ck_transaction_amount_positive"):
        transaction_service.update(stored_ada, account_of_ada.id, created.id, negative)


def test_update_refuses_a_reader(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.READER)
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    with pytest.raises(AccountActionForbiddenError):
        transaction_service.update(stored_grace, account_of_ada.id, created.id, TransactionUpdate(amount=990))

    assert amounts_of(session, account_of_ada) == [1250]


def test_update_refuses_a_person_who_is_not_a_member(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    with pytest.raises(AccountNotFoundError):
        transaction_service.update(stored_grace, account_of_ada.id, created.id, TransactionUpdate(amount=990))

    assert amounts_of(session, account_of_ada) == [1250]


def test_update_refuses_a_transaction_that_does_not_exist(
    transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    with pytest.raises(TransactionNotFoundError):
        transaction_service.update(stored_ada, account_of_ada.id, uuid.uuid4(), TransactionUpdate(amount=990))


def test_delete_removes_the_transaction_and_keeps_the_others(
    session: Session, transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    lunch = transaction_service.create(stored_ada, account_of_ada.id, new_transaction(amount=1250))
    transaction_service.create(stored_ada, account_of_ada.id, new_transaction(amount=990))

    transaction_service.delete(stored_ada, account_of_ada.id, lunch.id)

    assert amounts_of(session, account_of_ada) == [990]
    with pytest.raises(TransactionNotFoundError):
        transaction_service.get(stored_ada, account_of_ada.id, lunch.id)


def test_the_service_commits_the_delete(
    session: Session, transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    transaction_service.delete(stored_ada, account_of_ada.id, created.id)

    # A rollback removes only the changes after the last commit.
    session.rollback()
    assert amounts_of(session, account_of_ada) == []


def test_a_writer_can_delete_a_transaction_of_a_different_member(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.WRITER)
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    transaction_service.delete(stored_grace, account_of_ada.id, created.id)

    assert amounts_of(session, account_of_ada) == []


def test_delete_refuses_a_reader(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.READER)
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    with pytest.raises(AccountActionForbiddenError):
        transaction_service.delete(stored_grace, account_of_ada.id, created.id)

    assert amounts_of(session, account_of_ada) == [1250]


def test_delete_refuses_a_person_who_is_not_a_member(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    with pytest.raises(AccountNotFoundError):
        transaction_service.delete(stored_grace, account_of_ada.id, created.id)

    assert amounts_of(session, account_of_ada) == [1250]


def test_delete_refuses_a_transaction_that_does_not_exist(
    transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    with pytest.raises(TransactionNotFoundError):
        transaction_service.delete(stored_ada, account_of_ada.id, uuid.uuid4())


def test_an_expense_in_an_answer_has_no_counter_account_and_no_counter_amount(
    transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    assert (created.counter_account_id, created.counter_account_name, created.counter_amount) == (None, None, None)


def test_get_gives_a_transfer_with_its_counter_account(
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    transfer_of_ada: Transaction,
) -> None:
    transfer = transaction_service.get(stored_ada, account_of_ada.id, transfer_of_ada.id)

    assert (transfer.id, transfer.kind, transfer.category) == (transfer_of_ada.id, TransactionKind.TRANSFER, None)
    assert (transfer.account_id, transfer.amount, transfer.currency) == (account_of_ada.id, 5000, "EUR")
    assert (transfer.counter_account_id, transfer.counter_account_name) == (savings_of_ada.id, "Rainy day")
    # The two accounts have the same currency, so the counter account receives the amount.
    assert transfer.counter_amount is None


def test_get_gives_the_same_transfer_through_its_counter_account(
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    transfer_of_ada: Transaction,
) -> None:
    through_the_counter_account = transaction_service.get(stored_ada, savings_of_ada.id, transfer_of_ada.id)

    # The account that the money leaves is the same in the two answers, and so is the counter account.
    assert through_the_counter_account == transaction_service.get(stored_ada, account_of_ada.id, transfer_of_ada.id)
    assert through_the_counter_account.account_id == account_of_ada.id


def test_a_transfer_between_two_currencies_has_the_two_amounts_and_the_currency_of_the_first_one(
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    dollars_of_ada: Account,
    transfer_to_dollars: Transaction,
) -> None:
    for path_account in (account_of_ada, dollars_of_ada):
        transfer = transaction_service.get(stored_ada, path_account.id, transfer_to_dollars.id)

        # The currency is the one of the account that the money leaves, also through the counter account.
        assert (transfer.amount, transfer.currency, transfer.counter_amount) == (5000, "EUR", 5400)
        assert (transfer.counter_account_id, transfer.counter_account_name) == (dollars_of_ada.id, "Travel")


@pytest.mark.parametrize("role", AccountRole)
def test_a_member_of_only_the_counter_account_reads_the_transfer(
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    transfer_of_ada: Transaction,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(savings_of_ada, stored_grace, role)

    transfer = transaction_service.get(stored_grace, savings_of_ada.id, transfer_of_ada.id)

    assert (transfer.id, transfer.account_id, transfer.amount) == (transfer_of_ada.id, account_of_ada.id, 5000)
    # The person is a member of the counter account, so its name is there.
    assert (transfer.counter_account_id, transfer.counter_account_name) == (savings_of_ada.id, "Rainy day")
    # The account that the money leaves stays closed for the person.
    with pytest.raises(AccountNotFoundError):
        transaction_service.get(stored_grace, account_of_ada.id, transfer_of_ada.id)


@pytest.mark.parametrize("role", AccountRole)
def test_a_person_who_cannot_see_the_counter_account_does_not_learn_its_name(
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    transfer_of_ada: Transaction,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account_of_ada, stored_grace, role)

    transfer = transaction_service.get(stored_grace, account_of_ada.id, transfer_of_ada.id)

    assert (transfer.id, transfer.amount, transfer.currency) == (transfer_of_ada.id, 5000, "EUR")
    assert (transfer.counter_account_id, transfer.counter_account_name) == (savings_of_ada.id, None)


def test_a_transfer_is_not_a_transaction_of_a_third_account(
    transaction_service: TransactionService, stored_ada: User, dollars_of_ada: Account, transfer_of_ada: Transaction
) -> None:
    with pytest.raises(TransactionNotFoundError):
        transaction_service.get(stored_ada, dollars_of_ada.id, transfer_of_ada.id)


@pytest.mark.parametrize("through", ["account_of_ada", "savings_of_ada"])
def test_a_writer_of_the_two_accounts_changes_a_transfer_through_each_of_them(
    request: pytest.FixtureRequest,
    session: Session,
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    transfer_of_ada: Transaction,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    through: str,
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.WRITER)
    add_member(savings_of_ada, stored_grace, AccountRole.WRITER)
    path_account: Account = request.getfixturevalue(through)

    changed = transaction_service.update(
        stored_grace, path_account.id, transfer_of_ada.id, TransactionUpdate(amount=7500, description="Rainy days")
    )

    assert (changed.amount, changed.description) == (7500, "Rainy days")
    # The two accounts of the transfer do not change, and the answer is the same through each account.
    assert (changed.account_id, changed.counter_account_id) == (account_of_ada.id, savings_of_ada.id)
    assert changed.counter_account_name == "Rainy day"
    assert [(row.amount, row.description) for row in rows_of(session, account_of_ada)] == [(7500, "Rainy days")]


@pytest.mark.parametrize("through", ["account_of_ada", "savings_of_ada"])
def test_a_writer_of_the_two_accounts_removes_a_transfer_through_each_of_them(
    request: pytest.FixtureRequest,
    session: Session,
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    transfer_of_ada: Transaction,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    through: str,
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.WRITER)
    add_member(savings_of_ada, stored_grace, AccountRole.WRITER)
    path_account: Account = request.getfixturevalue(through)

    transaction_service.delete(stored_grace, path_account.id, transfer_of_ada.id)

    assert amounts_of(session, account_of_ada) == []


@pytest.mark.parametrize(
    ("writes_in", "role_in_the_second"),
    [
        ("account_of_ada", AccountRole.READER),
        ("account_of_ada", None),
        ("savings_of_ada", AccountRole.READER),
        ("savings_of_ada", None),
    ],
)
def test_a_person_with_no_right_to_write_in_the_second_account_cannot_change_or_remove_a_transfer(
    request: pytest.FixtureRequest,
    session: Session,
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    transfer_of_ada: Transaction,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    writes_in: str,
    role_in_the_second: AccountRole | None,
) -> None:
    path_account: Account = request.getfixturevalue(writes_in)
    second = savings_of_ada if path_account is account_of_ada else account_of_ada
    add_member(path_account, stored_grace, AccountRole.OWNER)
    if role_in_the_second is not None:
        add_member(second, stored_grace, role_in_the_second)

    with pytest.raises(TransferAccountForbiddenError):
        transaction_service.update(stored_grace, path_account.id, transfer_of_ada.id, TransactionUpdate(amount=1))
    with pytest.raises(TransferAccountForbiddenError):
        transaction_service.delete(stored_grace, path_account.id, transfer_of_ada.id)

    assert amounts_of(session, account_of_ada) == [5000]
    # The person can still read the transfer.
    assert transaction_service.get(stored_grace, path_account.id, transfer_of_ada.id).amount == 5000


@pytest.mark.parametrize("through", ["account_of_ada", "savings_of_ada"])
def test_a_reader_of_the_account_of_the_path_gets_the_refusal_of_that_account_for_a_transfer(
    request: pytest.FixtureRequest,
    session: Session,
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    transfer_of_ada: Transaction,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    through: str,
) -> None:
    path_account: Account = request.getfixturevalue(through)
    second = savings_of_ada if path_account is account_of_ada else account_of_ada
    add_member(path_account, stored_grace, AccountRole.READER)
    add_member(second, stored_grace, AccountRole.OWNER)

    with pytest.raises(AccountActionForbiddenError):
        transaction_service.update(stored_grace, path_account.id, transfer_of_ada.id, TransactionUpdate(amount=1))
    with pytest.raises(AccountActionForbiddenError):
        transaction_service.delete(stored_grace, path_account.id, transfer_of_ada.id)

    assert amounts_of(session, account_of_ada) == [5000]


def test_a_transfer_is_not_there_when_a_parallel_request_deleted_its_second_account(
    transaction_service_with_removed_account: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    transfer_of_ada: Transaction,
) -> None:
    # The delete of an account removes its transfers too. So the answer is the same as after the delete.
    with pytest.raises(TransactionNotFoundError):
        transaction_service_with_removed_account.get(stored_ada, account_of_ada.id, transfer_of_ada.id)
    with pytest.raises(TransactionNotFoundError):
        transaction_service_with_removed_account.delete(stored_ada, account_of_ada.id, transfer_of_ada.id)


def test_update_changes_the_two_amounts_of_a_transfer_between_two_currencies(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    transfer_to_dollars: Transaction,
) -> None:
    changed = transaction_service.update(
        stored_ada, account_of_ada.id, transfer_to_dollars.id, TransactionUpdate(amount=10000, counter_amount=10700)
    )

    assert (changed.amount, changed.currency, changed.counter_amount) == (10000, "EUR", 10700)
    assert [(row.amount, row.counter_amount) for row in rows_of(session, account_of_ada)] == [(10000, 10700)]


def test_update_keeps_the_counter_amount_that_the_change_does_not_have(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    dollars_of_ada: Account,
    transfer_to_dollars: Transaction,
) -> None:
    # The path has the counter account.
    changed = transaction_service.update(
        stored_ada, dollars_of_ada.id, transfer_to_dollars.id, TransactionUpdate(amount=10000)
    )

    assert (changed.amount, changed.counter_amount) == (10000, 5400)
    assert [(row.amount, row.counter_amount) for row in rows_of(session, account_of_ada)] == [(10000, 5400)]


def test_update_cannot_remove_the_counter_amount_of_a_transfer_between_two_currencies(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    transfer_to_dollars: Transaction,
) -> None:
    with pytest.raises(TransferCounterAmountRequiredError):
        transaction_service.update(
            stored_ada, account_of_ada.id, transfer_to_dollars.id, TransactionUpdate(amount=1, counter_amount=None)
        )

    # The amount of the refused change is not there.
    assert [(row.amount, row.counter_amount) for row in rows_of(session, account_of_ada)] == [(5000, 5400)]


def test_update_refuses_a_counter_amount_for_a_transfer_in_one_currency(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    transfer_of_ada: Transaction,
) -> None:
    with pytest.raises(TransferCounterAmountNotAllowedError):
        transaction_service.update(
            stored_ada, account_of_ada.id, transfer_of_ada.id, TransactionUpdate(amount=1, counter_amount=5000)
        )

    assert [(row.amount, row.counter_amount) for row in rows_of(session, account_of_ada)] == [(5000, None)]


def test_update_refuses_a_category_for_a_transfer(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    transfer_of_ada: Transaction,
    add_category: Callable[[User, str, CategoryKind], Category],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)

    # The refusal is the same for a category that the person does not have, so the person learns nothing.
    for category_id in (food.id, uuid.uuid4()):
        with pytest.raises(TransferCategoryError):
            transaction_service.update(
                stored_ada, account_of_ada.id, transfer_of_ada.id, TransactionUpdate(amount=1, category_id=category_id)
            )

    assert [(row.amount, row.category_id) for row in rows_of(session, account_of_ada)] == [(5000, None)]


def test_update_refuses_a_counter_amount_for_an_expense(
    session: Session, transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    with pytest.raises(TransactionCounterAmountError):
        transaction_service.update(
            stored_ada, account_of_ada.id, created.id, TransactionUpdate(amount=1, counter_amount=990)
        )

    assert [(row.amount, row.counter_amount) for row in rows_of(session, account_of_ada)] == [(1250, None)]


def test_update_accepts_null_for_a_value_that_the_transaction_does_not_have(
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    transfer_of_ada: Transaction,
) -> None:
    expense = transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    # A form sends each field, also the ones that a transaction of this kind does not have.
    changed_expense = transaction_service.update(
        stored_ada, account_of_ada.id, expense.id, TransactionUpdate(amount=990, counter_amount=None)
    )
    changed_transfer = transaction_service.update(
        stored_ada,
        account_of_ada.id,
        transfer_of_ada.id,
        TransactionUpdate(amount=7500, category_id=None, counter_amount=None),
    )

    assert (changed_expense.amount, changed_expense.counter_amount) == (990, None)
    assert (changed_transfer.amount, changed_transfer.category, changed_transfer.counter_amount) == (7500, None, None)


def test_create_records_a_transfer_as_one_row_with_no_counter_amount(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transfer_to(savings_of_ada))

    # The counter account has no row of its own.
    assert rows_of(session, savings_of_ada) == []
    (row,) = rows_of(session, account_of_ada)
    assert (row.id, row.kind, row.amount, row.date) == (created.id, TransactionKind.TRANSFER, 5000, DAY)
    assert (row.counter_account_id, row.counter_amount) == (savings_of_ada.id, None)
    assert (row.category_id, row.created_by) == (None, stored_ada.id)


def test_create_gives_the_transfer_as_the_client_sees_it(
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
) -> None:
    created = transaction_service.create(stored_ada, account_of_ada.id, new_transfer_to(savings_of_ada))

    assert (created.kind, created.account_id, created.amount) == (TransactionKind.TRANSFER, account_of_ada.id, 5000)
    assert (created.currency, created.category, created.created_by) == ("EUR", None, stored_ada.id)
    assert (created.counter_account_id, created.counter_account_name) == (savings_of_ada.id, "Rainy day")
    assert created.counter_amount is None
    assert transaction_service.get(stored_ada, account_of_ada.id, created.id) == created
    assert transaction_service.get(stored_ada, savings_of_ada.id, created.id) == created


def test_create_records_a_transfer_between_two_currencies_with_the_two_amounts(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    dollars_of_ada: Account,
) -> None:
    created = transaction_service.create(
        stored_ada, account_of_ada.id, new_transfer_to(dollars_of_ada, arrives_as=5400)
    )

    assert (created.amount, created.currency, created.counter_amount) == (5000, "EUR", 5400)
    assert (created.counter_account_id, created.counter_account_name) == (dollars_of_ada.id, "Travel")
    assert [(row.amount, row.counter_amount) for row in rows_of(session, account_of_ada)] == [(5000, 5400)]


def test_a_transfer_changes_the_balance_of_its_two_accounts(
    transaction_service: TransactionService,
    account_service: AccountService,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    dollars_of_ada: Account,
) -> None:
    transaction_service.create(stored_ada, account_of_ada.id, new_transfer_to(savings_of_ada, amount=3000))
    transaction_service.create(stored_ada, account_of_ada.id, new_transfer_to(dollars_of_ada, arrives_as=5400))

    balances = [
        account_service.get(stored_ada, each.id).balance for each in (account_of_ada, savings_of_ada, dollars_of_ada)
    ]
    # The account in the second currency receives the counter amount.
    assert balances == [-8000, 3000, 5400]


def test_create_refuses_a_transfer_between_two_currencies_with_no_counter_amount(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    dollars_of_ada: Account,
) -> None:
    with pytest.raises(TransferCounterAmountRequiredError):
        transaction_service.create(stored_ada, account_of_ada.id, new_transfer_to(dollars_of_ada))

    assert amounts_of(session, account_of_ada) == []


def test_create_refuses_a_transfer_in_one_currency_with_a_counter_amount(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
) -> None:
    # Also a counter amount that is the same as the amount.
    with pytest.raises(TransferCounterAmountNotAllowedError):
        transaction_service.create(stored_ada, account_of_ada.id, new_transfer_to(savings_of_ada, arrives_as=5000))

    assert amounts_of(session, account_of_ada) == []


def test_create_refuses_a_transfer_to_the_same_account(
    session: Session, transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    with pytest.raises(TransferSameAccountError):
        transaction_service.create(stored_ada, account_of_ada.id, new_transfer_to(account_of_ada))

    assert amounts_of(session, account_of_ada) == []


@pytest.mark.parametrize("role", [AccountRole.WRITER, AccountRole.OWNER])
def test_a_member_with_the_right_to_write_in_the_two_accounts_records_a_transfer(
    session: Session,
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.WRITER)
    add_member(savings_of_ada, stored_grace, role)

    created = transaction_service.create(stored_grace, account_of_ada.id, new_transfer_to(savings_of_ada))

    assert (created.created_by, created.counter_account_name) == (stored_grace.id, "Rainy day")
    assert amounts_of(session, account_of_ada) == [5000]


def test_create_refuses_a_transfer_to_an_account_where_the_person_is_a_reader(
    session: Session,
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.OWNER)
    add_member(savings_of_ada, stored_grace, AccountRole.READER)

    with pytest.raises(TransferAccountForbiddenError):
        transaction_service.create(stored_grace, account_of_ada.id, new_transfer_to(savings_of_ada))

    assert amounts_of(session, account_of_ada) == []


def test_create_refuses_a_transfer_from_an_account_where_the_person_is_a_reader(
    session: Session,
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
) -> None:
    add_member(account_of_ada, stored_grace, AccountRole.READER)
    add_member(savings_of_ada, stored_grace, AccountRole.OWNER)

    # The refusal is the one of the account of the path.
    with pytest.raises(AccountActionForbiddenError):
        transaction_service.create(stored_grace, account_of_ada.id, new_transfer_to(savings_of_ada))

    assert amounts_of(session, account_of_ada) == []


def test_create_refuses_a_counter_account_that_the_person_cannot_see(
    session: Session,
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    savings: Account,
) -> None:
    # The person is not a member of the second account.
    with pytest.raises(TransferCounterAccountNotFoundError):
        transaction_service.create(stored_ada, account_of_ada.id, new_transfer_to(savings))
    # The same error as for an account that does not exist, so a person learns nothing.
    with pytest.raises(TransferCounterAccountNotFoundError):
        transaction_service.create(
            stored_ada,
            account_of_ada.id,
            TransactionCreate(kind="transfer", amount=5000, date=DAY, counter_account_id=uuid.uuid4()),
        )

    assert amounts_of(session, account_of_ada) == []


def test_a_person_who_cannot_see_the_counter_account_does_not_learn_its_currency(
    transaction_service: TransactionService, stored_ada: User, account_of_ada: Account, dollars: Account
) -> None:
    # The check of the counter account comes before the check of the counter amount.
    with pytest.raises(TransferCounterAccountNotFoundError):
        transaction_service.create(stored_ada, account_of_ada.id, new_transfer_to(dollars))
    with pytest.raises(TransferCounterAccountNotFoundError):
        transaction_service.create(stored_ada, account_of_ada.id, new_transfer_to(dollars, arrives_as=5400))


def test_a_person_with_no_right_to_write_learns_nothing_about_a_counter_account(
    transaction_service: TransactionService, stored_grace: User, account_of_ada: Account, savings_of_ada: Account
) -> None:
    # The check of the account of the path comes before the check of the counter account.
    with pytest.raises(AccountNotFoundError):
        transaction_service.create(stored_grace, account_of_ada.id, new_transfer_to(savings_of_ada))


def test_create_refuses_a_counter_account_that_a_parallel_request_removed(
    session: Session,
    transaction_service: TransactionService,
    transaction_service_with_removed_account: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
) -> None:
    # The commit of this transaction makes the rows of the user and of the accounts final.
    transaction_service.create(stored_ada, account_of_ada.id, new_transaction())

    # The search of this service finds the counter account, and then the database has no row for it.
    with pytest.raises(TransferCounterAccountNotFoundError):
        transaction_service_with_removed_account.create(
            stored_ada,
            account_of_ada.id,
            TransactionCreate(kind="transfer", amount=5000, date=DAY, counter_account_id=uuid.uuid4()),
        )

    assert amounts_of(session, account_of_ada) == [1250]
    # The session is not broken, so the service works after the refusal.
    transaction_service.create(stored_ada, account_of_ada.id, new_transfer_to(savings_of_ada))
    assert amounts_of(session, account_of_ada) == [1250, 5000]


def test_create_does_not_hide_a_refusal_of_the_database_for_a_transfer_with_a_different_cause(
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
) -> None:
    # The commit of this transaction makes the rows of the user and of the accounts final.
    transaction_service.create(stored_ada, account_of_ada.id, new_transaction())
    # These values did not go through the checks of the model. The database refuses the long description.
    too_long = TransactionCreate.model_construct(
        kind=TransactionKind.TRANSFER,
        amount=500,
        date=DAY,
        description="a" * 201,
        category_id=None,
        counter_account_id=savings_of_ada.id,
        counter_amount=None,
    )

    with pytest.raises(IntegrityError, match="ck_transaction_description_length"):
        transaction_service.create(stored_ada, account_of_ada.id, too_long)


def test_the_list_of_a_person_with_no_transactions_is_an_empty_page(
    transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    assert transaction_service.list_for_user(stored_ada, query_of()) == TransactionPage(items=[], total=0)


def test_the_list_has_each_transaction_as_get_gives_it_from_the_newest(
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    dollars_of_ada: Account,
    add_category: Callable[[User, str, CategoryKind], Category],
    add_child: Callable[[Category, str], Category],
    record: Callable[..., Transaction],
) -> None:
    food = add_category(stored_ada, "Food", CategoryKind.EXPENSE)
    day = datetime.date(2027, 1, 20)
    recorded = [
        record(account_of_ada, TransactionKind.EXPENSE, 100, category=add_child(food, "Groceries"), on=day),
        record(savings_of_ada, TransactionKind.EXPENSE, 200, category=food, description="Snack"),
        record(account_of_ada, TransactionKind.INCOME, 300, on=datetime.date(2027, 1, 10)),
        record(account_of_ada, TransactionKind.TRANSFER, 400, to=savings_of_ada, on=datetime.date(2027, 1, 9)),
        record(dollars_of_ada, TransactionKind.TRANSFER, 500, to=account_of_ada, arrives_as=450, on=DAY.replace(day=8)),
    ]

    page = transaction_service.list_for_user(stored_ada, query_of())

    assert page.items == [transaction_service.get(stored_ada, each.account_id, each.id) for each in recorded]
    assert page.total == 5
    assert [item.currency for item in page.items] == ["EUR", "EUR", "EUR", "EUR", "USD"]
    assert [item.category for item in page.items[:3]] == [
        TransactionCategoryPublic(id=recorded[0].category_id, name="Groceries", parent_name="Food"),
        TransactionCategoryPublic(id=food.id, name="Food", parent_name=None),
        None,
    ]
    assert [item.counter_account_name for item in page.items] == [None, None, None, "Rainy day", "Everyday"]


def test_the_list_has_the_transactions_of_each_account_where_the_person_is_a_member_and_of_no_other_account(
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    dollars: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    record: Callable[..., Transaction],
) -> None:
    add_member(dollars, stored_grace, AccountRole.OWNER)
    add_member(savings_of_ada, stored_grace, AccountRole.READER)
    of_ada = record(account_of_ada, TransactionKind.EXPENSE, 100, on=datetime.date(2027, 1, 3))
    shared = record(savings_of_ada, TransactionKind.EXPENSE, 200, on=datetime.date(2027, 1, 2))
    of_grace = record(dollars, TransactionKind.EXPENSE, 300, on=datetime.date(2027, 1, 1))

    for_ada = transaction_service.list_for_user(stored_ada, query_of())
    for_grace = transaction_service.list_for_user(stored_grace, query_of())

    assert ([item.id for item in for_ada.items], for_ada.total) == ([of_ada.id, shared.id], 2)
    assert ([item.id for item in for_grace.items], for_grace.total) == ([shared.id, of_grace.id], 2)


@pytest.mark.parametrize("role", AccountRole)
def test_the_list_has_the_transactions_of_a_shared_account_for_a_member_with_each_role(
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    record: Callable[..., Transaction],
    role: AccountRole,
) -> None:
    add_member(account_of_ada, stored_grace, role)
    lunch = record(account_of_ada, TransactionKind.EXPENSE, 100)

    page = transaction_service.list_for_user(stored_grace, query_of())

    assert ([item.id for item in page.items], page.total) == ([lunch.id], 1)


def test_the_list_has_a_transfer_between_two_accounts_of_the_person_one_time(
    transaction_service: TransactionService, stored_ada: User, savings_of_ada: Account, transfer_of_ada: Transaction
) -> None:
    page = transaction_service.list_for_user(stored_ada, query_of())

    assert page.total == 1
    (transfer,) = page.items
    assert (transfer.id, transfer.account_id) == (transfer_of_ada.id, transfer_of_ada.account_id)
    assert (transfer.counter_account_id, transfer.counter_account_name) == (savings_of_ada.id, "Rainy day")


@pytest.mark.parametrize("role", AccountRole)
def test_the_list_of_a_member_of_only_the_counter_account_has_the_transfer(
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    transfer_of_ada: Transaction,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(savings_of_ada, stored_grace, role)

    page = transaction_service.list_for_user(stored_grace, query_of())

    # The answer is the same as the one that the person reads through the counter account.
    assert page.items == [transaction_service.get(stored_grace, savings_of_ada.id, transfer_of_ada.id)]
    assert (page.items[0].account_id, page.items[0].counter_account_name) == (account_of_ada.id, "Rainy day")


@pytest.mark.parametrize("role", AccountRole)
def test_the_list_does_not_tell_the_name_of_a_counter_account_that_the_person_cannot_see(
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    transfer_of_ada: Transaction,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    role: AccountRole,
) -> None:
    add_member(account_of_ada, stored_grace, role)

    page = transaction_service.list_for_user(stored_grace, query_of())

    assert page.items == [transaction_service.get(stored_grace, account_of_ada.id, transfer_of_ada.id)]
    assert (page.items[0].counter_account_id, page.items[0].counter_account_name) == (savings_of_ada.id, None)


def test_the_list_obeys_the_filters_and_the_page_of_the_query(
    transaction_service: TransactionService,
    stored_ada: User,
    account_of_ada: Account,
    savings_of_ada: Account,
    record: Callable[..., Transaction],
) -> None:
    markets = [
        record(
            account_of_ada, TransactionKind.EXPENSE, 100 + number, description="Market", on=DAY.replace(day=20 - number)
        )
        for number in range(5)
    ]
    record(account_of_ada, TransactionKind.EXPENSE, 100, description="Bus")
    record(account_of_ada, TransactionKind.INCOME, 100, description="Market refund")
    record(savings_of_ada, TransactionKind.EXPENSE, 100, description="Market")

    page = transaction_service.list_for_user(
        stored_ada, query_of(account_id=account_of_ada.id, kind="expense", q="market", limit=2, offset=2)
    )

    assert [item.id for item in page.items] == [markets[2].id, markets[3].id]
    # The total counts all the transactions that match the filters, and not only the page.
    assert page.total == 5


def test_the_list_refuses_the_filter_of_an_account_where_the_person_is_not_a_member(
    transaction_service: TransactionService,
    stored_ada: User,
    stored_grace: User,
    account_of_ada: Account,
    savings: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    record: Callable[..., Transaction],
) -> None:
    add_member(savings, stored_grace, AccountRole.OWNER)
    # The person sees this transfer through their own account. The counter account stays closed.
    record(account_of_ada, TransactionKind.TRANSFER, 100, to=savings)

    with pytest.raises(AccountNotFoundError):
        transaction_service.list_for_user(stored_ada, query_of(account_id=savings.id))


def test_the_list_refuses_the_filter_of_an_account_that_does_not_exist(
    transaction_service: TransactionService, stored_ada: User, account_of_ada: Account
) -> None:
    with pytest.raises(AccountNotFoundError):
        transaction_service.list_for_user(stored_ada, query_of(account_id=uuid.uuid4()))


@pytest.mark.parametrize("role", AccountRole)
def test_the_filter_of_a_shared_account_gives_its_transactions_to_a_member_with_each_role(
    transaction_service: TransactionService,
    stored_grace: User,
    account_of_ada: Account,
    savings: Account,
    add_member: Callable[[Account, User, AccountRole], AccountMember],
    record: Callable[..., Transaction],
    role: AccountRole,
) -> None:
    add_member(account_of_ada, stored_grace, role)
    add_member(savings, stored_grace, AccountRole.OWNER)
    shared = record(account_of_ada, TransactionKind.EXPENSE, 100)
    record(savings, TransactionKind.EXPENSE, 200)

    page = transaction_service.list_for_user(stored_grace, query_of(account_id=account_of_ada.id))

    assert ([item.id for item in page.items], page.total) == ([shared.id], 1)


def test_the_list_needs_the_same_number_of_queries_for_many_accounts_and_many_transactions(
    transaction_service: TransactionService,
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
        record(account_of_ada, TransactionKind.EXPENSE, 100 + number, category=category)
        record(savings_of_ada, TransactionKind.EXPENSE, 200 + number, category=category)
        record(account_of_ada, TransactionKind.TRANSFER, 300 + number, to=dollars_of_ada, arrives_as=330)
    before = count_queries()

    page = transaction_service.list_for_user(stored_ada, query_of())

    # One query gives the page, and one query counts. No query is for one account or for one transaction.
    assert count_queries() - before == 2
    assert (len(page.items), page.total) == (12, 12)
    before = count_queries()

    transaction_service.list_for_user(stored_ada, query_of(account_id=account_of_ada.id))

    # One more query checks the account of the filter.
    assert count_queries() - before == 3
