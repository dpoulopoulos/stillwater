from sqlmodel import Session

from app.models.user import User
from app.repositories.user import UserRepository


class LateUserRepository(UserRepository):
    """A repository that does not find the user at the first search.

    It acts as the database does for the second of two parallel first requests: the search finds
    no row, and then the other request saves its row.
    """

    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.searches = 0

    def get_by_issuer_and_subject(self, issuer: str, subject: str) -> User | None:
        self.searches += 1
        if self.searches == 1:
            return None
        return super().get_by_issuer_and_subject(issuer, subject)
