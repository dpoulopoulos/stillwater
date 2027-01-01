import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import DateTime, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models.account import Account, AccountType


def test_the_database_keeps_an_account(session: Session) -> None:
    account = Account(name="Everyday", type=AccountType.CURRENT, currency="EUR")
    session.add(account)
    session.flush()
    account_id = account.id
    # Remove the account from the memory of the session, so the next line reads the row of the database.
    session.expire_all()

    stored = session.exec(select(Account).where(Account.id == account_id)).one()

    assert isinstance(stored.id, uuid.UUID)
    assert (stored.name, stored.type, stored.currency) == ("Everyday", AccountType.CURRENT, "EUR")
    assert datetime.now(UTC) - stored.created_at < timedelta(minutes=1)


def test_the_database_keeps_the_time_zone_of_created_at(session: Session) -> None:
    columns = {column["name"]: column for column in inspect(session.connection()).get_columns("account")}

    created_at = columns["created_at"]["type"]

    assert isinstance(created_at, DateTime)
    assert created_at.timezone is True


def test_an_account_needs_a_name(session: Session) -> None:
    # The type check does not permit this account. The database must refuse it too.
    session.add(Account(name=None, type=AccountType.CASH, currency="EUR"))  # type: ignore[arg-type]

    with pytest.raises(IntegrityError, match='"name"'):
        session.flush()


@pytest.mark.parametrize("account_type", AccountType)
def test_the_database_accepts_each_type_of_the_list(session: Session, account_type: AccountType) -> None:
    account = Account(name="Everyday", type=account_type, currency="EUR")
    session.add(account)
    session.flush()
    account_id = account.id
    session.expire_all()

    assert session.exec(select(Account).where(Account.id == account_id)).one().type == account_type


def test_the_database_refuses_a_type_that_is_not_in_the_list(session: Session) -> None:
    # The type check does not permit this account. The database must refuse it too.
    session.add(Account(name="Everyday", type="brokerage", currency="EUR"))  # type: ignore[arg-type]

    with pytest.raises(IntegrityError, match="ck_account_type_valid"):
        session.flush()


@pytest.mark.parametrize("currency", ["eur", "Eur", "EU", "EURO", "E1R", "EU ", ""])
def test_the_database_refuses_a_currency_that_is_not_three_capital_letters(session: Session, currency: str) -> None:
    session.add(Account(name="Everyday", type=AccountType.CURRENT, currency=currency))

    with pytest.raises(IntegrityError, match="ck_account_currency_format"):
        session.flush()


def test_a_new_account_has_the_opening_balance_zero(session: Session) -> None:
    account = Account(name="Everyday", type=AccountType.CURRENT, currency="EUR")
    session.add(account)
    session.flush()
    account_id = account.id
    session.expire_all()

    assert session.exec(select(Account).where(Account.id == account_id)).one().opening_balance == 0


def test_a_row_that_gives_no_opening_balance_gets_zero(session: Session) -> None:
    # A script or an old version of the app can write a row without the column.
    account_id = (
        session.connection()
        .execute(
            text(
                "INSERT INTO account (id, created_at, name, type, currency) "
                "VALUES (gen_random_uuid(), now(), 'Everyday', 'current', 'EUR') RETURNING id"
            )
        )
        .scalar_one()
    )

    assert session.exec(select(Account).where(Account.id == account_id)).one().opening_balance == 0


# The largest and the smallest value of a 64-bit integer.
@pytest.mark.parametrize("opening_balance", [10000, -25000, 2**63 - 1, -(2**63)])
def test_the_database_keeps_an_opening_balance_with_a_sign(session: Session, opening_balance: int) -> None:
    account = Account(name="Card", type=AccountType.CREDIT_CARD, currency="EUR", opening_balance=opening_balance)
    session.add(account)
    session.flush()
    account_id = account.id
    session.expire_all()

    assert session.exec(select(Account).where(Account.id == account_id)).one().opening_balance == opening_balance
