import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.database import SessionDep, get_engine
from app.models.user import User


def test_a_commit_in_a_test_does_not_reach_the_database(session: Session, google_issuer: str) -> None:
    user = User(issuer=google_issuer, subject="1234", email="ada@example.com")
    session.add(user)
    session.commit()

    # A second connection sees only the data that is really in the database.
    with Session(get_engine()) as other_session:
        assert other_session.get(User, user.id) is None


def test_a_commit_in_a_route_does_not_reach_the_database(
    browser: TestClient, session: Session, google_issuer: str
) -> None:
    assert isinstance(browser.app, FastAPI)

    @browser.app.post("/users", tags=["test"])
    def add_user(route_session: SessionDep) -> uuid.UUID:
        user = User(issuer=google_issuer, subject="1234", email="ada@example.com")
        route_session.add(user)
        route_session.commit()
        return user.id

    user_id = uuid.UUID(browser.post("/users").json())

    # The test sees the row of the route, because the two use one session.
    assert session.get(User, user_id) is not None
    with Session(get_engine()) as other_session:
        assert other_session.get(User, user_id) is None
