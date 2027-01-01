from sqlmodel import Session

from app.models.transaction import Transaction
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
