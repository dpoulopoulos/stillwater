from sqlmodel import Session, select

from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """The queries on the user table."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, User)

    def get_by_issuer_and_subject(self, issuer: str, subject: str) -> User | None:
        """Give the person that this issuer knows by this subject, or `None` when there is no row."""
        statement = select(User).where(User.issuer == issuer, User.subject == subject)
        return self.session.exec(statement).first()
