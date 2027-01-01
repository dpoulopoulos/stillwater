from sqlmodel import Session

from app.models.transaction import Transaction
from app.repositories.base import BaseRepository


class TransactionRepository(BaseRepository[Transaction]):
    """The queries on the transaction table. For now, it has only the operations of each repository."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Transaction)
