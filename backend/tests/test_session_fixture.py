from sqlmodel import Session

from app.database import get_engine
from app.models.user import User


def test_a_commit_in_a_test_does_not_reach_the_database(session: Session) -> None:
    user = User(issuer="https://accounts.google.com", subject="1234", email="ada@example.com")
    session.add(user)
    session.commit()

    # A second connection sees only the data that is really in the database.
    with Session(get_engine()) as other_session:
        assert other_session.get(User, user.id) is None
