import datetime
import os
import smtplib
import threading
import uuid
from collections.abc import Callable, Iterator
from email.message import EmailMessage
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

import httpx2
import jinja2
import pytest
from alembic import command
from alembic.config import Config
from fastapi import BackgroundTasks, Depends, FastAPI
from fastapi.testclient import TestClient
from fastgate import Provider, User, current_user
from sqlalchemy import CheckConstraint, Table, UniqueConstraint, delete, event, make_url, text
from sqlmodel import Field, Session, SQLModel, col

# The app reads its settings when Python imports it, so the values must be there first.
# Without a DATABASE_URL, the tests use the database that `docker compose up db` starts.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://stillwater:stillwater@localhost:5432/stillwater")
# A sample value, so the tests need no real secret.
os.environ.setdefault("SESSION_SECRET", "a-sample-secret-only-for-the-tests")
# Sample values of a Google client, so the tests need no real client. No test connects to Google,
# so a real value from the shell has no use. These values replace it, and each test gets the same ones.
os.environ["GOOGLE_CLIENT_ID"] = "sample-client-id.apps.googleusercontent.com"
os.environ["GOOGLE_CLIENT_SECRET"] = "sample-client-secret"
os.environ["GOOGLE_REDIRECT_URI"] = "http://localhost:8000/api/auth/google/callback"
# Sample values of a mail server, so the tests need no real one. No test connects to a mail server.
os.environ["SMTP_HOST"] = "smtp.example.com"
os.environ["EMAIL_FROM"] = "stillwater@example.com"

from app import database, default_categories, email_templates, mail
from app.auth import GOOGLE_ISSUER, google_config
from app.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.main import app, create_app
from app.models.account import Account, AccountMember, AccountRole, AccountType
from app.models.category import Category, CategoryKind
from app.models.transaction import Transaction, TransactionKind
from app.models.user import User as StoredUser
from app.repositories.account import AccountRepository
from app.repositories.account_member import AccountMemberRepository
from app.repositories.category import CategoryRepository
from app.repositories.transaction import TransactionRepository
from app.repositories.user import UserRepository
from app.services.account import AccountService
from app.services.category import CategoryService
from app.services.transaction import TransactionService
from app.services.user import UserService
from app.settings import get_database_settings, get_settings
from tests.failing_category_repository import FailingCategoryRepository
from tests.fake_google import FakeGoogle
from tests.fake_smtp import FakeSmtp
from tests.late_account_member_repository import LateAccountMemberRepository
from tests.late_category_repository import LateCategoryRepository
from tests.late_user_repository import LateUserRepository
from tests.meeting_account_member_repository import MeetingAccountMemberRepository
from tests.removed_account_repository import RemovedAccountRepository
from tests.removed_category_repository import RemovedCategoryRepository
from tests.silent_proxy import SilentProxy

BACKEND_FOLDER = Path(__file__).parent.parent


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    """Give the settings of Alembic.

    They come from pyproject.toml only. With alembic.ini, Alembic also changes the logging of the tests.
    """
    return Config(toml_file=BACKEND_FOLDER / "pyproject.toml")


@pytest.fixture(scope="session", autouse=True)
def migrated_database(alembic_config: Config) -> None:
    """Apply the migrations one time, before the first test, so the database has each table of the app."""
    command.upgrade(alembic_config, "head")


@pytest.fixture(autouse=True)
def fresh_caches() -> Iterator[None]:
    """Make each test read the settings and make the engine again."""
    get_settings.cache_clear()
    get_database_settings.cache_clear()
    database.get_engine.cache_clear()
    yield
    # Close the connections of the engine of the test. Without this, a connection stays open until Python
    # removes its engine from the memory, and a full run uses all the connections that Postgres permits.
    if database.get_engine.cache_info().currsize:
        database.get_engine().dispose()
    get_settings.cache_clear()
    get_database_settings.cache_clear()
    database.get_engine.cache_clear()


@pytest.fixture
def google_issuer() -> str:
    """Give the issuer of a person who signed in with Google."""
    return GOOGLE_ISSUER


@pytest.fixture
def kept_environment() -> Iterator[None]:
    """Put each environment variable back after the test. Use it for code that sets variables itself."""
    saved = dict(os.environ)
    yield
    os.environ.clear()
    os.environ.update(saved)


@pytest.fixture
def session() -> Iterator[Session]:
    """Give a test a database session, and undo the changes of the test at the end."""
    with database.get_engine().connect() as connection:
        transaction = connection.begin()
        # A commit or a rollback in the test stays inside this transaction.
        with Session(connection, join_transaction_mode="create_savepoint") as test_session:
            yield test_session
        transaction.rollback()


@pytest.fixture
def count_queries(session: Session) -> Iterator[Callable[[], int]]:
    """Give a test a function that tells how many statements the session sent to the database until now.

    A test reads the number before and after an operation. The difference is the number of the
    queries of the operation.
    """
    connection = session.connection()
    statements: list[str] = []

    def keep(conn: object, cursor: object, statement: str, *rest: object) -> None:
        statements.append(statement)

    event.listen(connection, "before_cursor_execute", keep)
    yield lambda: len(statements)
    event.remove(connection, "before_cursor_execute", keep)


@pytest.fixture
def background_tasks() -> BackgroundTasks:
    """Give a test the list of the tasks that FastAPI runs after the answer of a request goes out.

    Nothing runs the tasks here. A test that needs their result must run them.
    """
    return BackgroundTasks()


@pytest.fixture
def user_service(session: Session, background_tasks: BackgroundTasks) -> UserService:
    """Give a test a user service. The `session` fixture removes its rows after the test."""
    return UserService(session, UserRepository(session), CategoryRepository(session), background_tasks)


@pytest.fixture
def late_user_service(session: Session, background_tasks: BackgroundTasks) -> UserService:
    """Give a test a user service that finds no user at its first search.

    It acts as the second of two parallel first requests does.
    """
    return UserService(session, LateUserRepository(session), CategoryRepository(session), background_tasks)


@pytest.fixture
def user_service_without_categories(session: Session, background_tasks: BackgroundTasks) -> UserService:
    """Give a test a user service that cannot write categories.

    It acts as a first request does when the write of the default set fails.
    """
    return UserService(session, UserRepository(session), FailingCategoryRepository(session), background_tasks)


@pytest.fixture
def ada(google_issuer: str) -> User:
    """Give a test a person who signed in with Google, with a verified email."""
    return User(id="1234", issuer=google_issuer, email="ada@example.com", name="Ada Lovelace", email_verified=True)


@pytest.fixture
def grace(google_issuer: str) -> User:
    """Give a test a second person who signed in with Google, with a verified email."""
    return User(id="5678", issuer=google_issuer, email="grace@example.com", name="Grace Hopper", email_verified=True)


@pytest.fixture
def stored_ada(session: Session, google_issuer: str) -> StoredUser:
    """Give a test a user who is in the database. The `session` fixture removes the row after the test."""
    user = StoredUser(issuer=google_issuer, subject="1234", email="ada@example.com", name="Ada Lovelace")
    session.add(user)
    session.flush()
    return user


@pytest.fixture
def stored_grace(session: Session, google_issuer: str) -> StoredUser:
    """Give a test a second user who is in the database. The `session` fixture removes the row after the test."""
    user = StoredUser(issuer=google_issuer, subject="5678", email="grace@example.com", name="Grace Hopper")
    session.add(user)
    session.flush()
    return user


@pytest.fixture
def add_account(session: Session) -> Callable[[str], Account]:
    """Give a test a function that puts an account with the given name in the database, with no members.

    The `session` fixture removes the rows after the test.
    """

    def do_add_account(name: str) -> Account:
        new_account = Account(name=name, type=AccountType.CURRENT, currency="EUR")
        session.add(new_account)
        session.flush()
        return new_account

    return do_add_account


@pytest.fixture
def add_member(session: Session) -> Callable[[Account, StoredUser, AccountRole], AccountMember]:
    """Give a test a function that makes a user a member of an account, with the given role.

    The `session` fixture removes the rows after the test.
    """

    def do_add_member(of_account: Account, user: StoredUser, role: AccountRole) -> AccountMember:
        member = AccountMember(account_id=of_account.id, user_id=user.id, role=role)
        session.add(member)
        session.flush()
        return member

    return do_add_member


@pytest.fixture
def add_category(session: Session) -> Callable[[StoredUser, str, CategoryKind], Category]:
    """Give a test a function that puts a top category of a user in the database, with the given name and kind.

    The `session` fixture removes the rows after the test.
    """

    def do_add_category(user: StoredUser, name: str, kind: CategoryKind) -> Category:
        category = Category(user_id=user.id, name=name, kind=kind)
        session.add(category)
        session.flush()
        return category

    return do_add_category


@pytest.fixture
def add_child(session: Session) -> Callable[[Category, str], Category]:
    """Give a test a function that puts a child of a category in the database, with the given name.

    The child gets the owner and the kind of its parent. The `session` fixture removes the rows after the test.
    """

    def do_add_child(parent: Category, name: str) -> Category:
        child = Category(user_id=parent.user_id, parent_id=parent.id, name=name, kind=parent.kind)
        session.add(child)
        session.flush()
        return child

    return do_add_child


@pytest.fixture
def category_service(session: Session) -> CategoryService:
    """Give a test a category service. The `session` fixture removes its rows after the test."""
    return CategoryService(session, CategoryRepository(session))


@pytest.fixture
def late_category_service(session: Session) -> CategoryService:
    """Give a test a category service that does not see, at its first search, what is in the database.

    It acts as the second of two parallel requests does: the one that makes the same name, or the one
    that deletes a category while the other request gives it a child.
    """
    return CategoryService(session, LateCategoryRepository(session))


@pytest.fixture
def category_service_with_removed_parent(session: Session) -> CategoryService:
    """Give a test a category service that finds, at its first search by ID, a parent that is not in the database.

    It acts as a request does when a parallel request deletes the parent of its new child.
    """
    return CategoryService(session, RemovedCategoryRepository(session))


@pytest.fixture
def write_default_set(tmp_path: Path) -> Callable[[str], Path]:
    """Give a test a function that writes the text of a default set to a YAML file, and gives the path of the file.

    The file is in a folder that pytest removes.
    """

    def do_write_default_set(text: str) -> Path:
        path = tmp_path / "default_categories.yaml"
        path.write_text(text, encoding="utf-8")
        return path

    return do_write_default_set


@pytest.fixture
def small_default_set(write_default_set: Callable[[str], Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """Put a small default set in the place of the set of the app: two expenses, one with two children, and one income.

    So a test does not depend on the file of the app, which a person can change.
    """
    path = write_default_set(
        "expense:\n"
        "  - name: Food\n"
        "    children:\n"
        "      - Groceries\n"
        "      - Restaurants\n"
        "  - name: Other\n"
        "income:\n"
        "  - name: Salary\n"
    )
    monkeypatch.setattr(default_categories, "DEFAULT_CATEGORIES", default_categories.load_default_categories(path))


@pytest.fixture
def account(session: Session) -> Account:
    """Give a test an account that is in the database, with no members.

    The `session` fixture removes the row after the test.
    """
    everyday = Account(name="Everyday", type=AccountType.CURRENT, currency="EUR")
    session.add(everyday)
    session.flush()
    return everyday


@pytest.fixture
def savings(session: Session) -> Account:
    """Give a test a second account that is in the database, with no members.

    It has the same currency as the first one. The `session` fixture removes the row after the test.
    """
    rainy_day = Account(name="Rainy day", type=AccountType.SAVINGS, currency="EUR")
    session.add(rainy_day)
    session.flush()
    return rainy_day


@pytest.fixture
def dollars(session: Session) -> Account:
    """Give a test an account in a second currency that is in the database, with no members.

    The `session` fixture removes the row after the test.
    """
    travel = Account(name="Travel", type=AccountType.CURRENT, currency="USD")
    session.add(travel)
    session.flush()
    return travel


@pytest.fixture
def record(session: Session, stored_ada: StoredUser) -> Callable[..., Transaction]:
    """Give a test a function that puts a transaction of an account in the database.

    The function gets the account, the kind and the amount. A transfer also needs `to`, the account
    that receives it, and can have `arrives_as`, the amount that this account receives in its own
    currency. A transaction can also have `on`, its day, a `description` and a `category`. With no
    day, the day is 2027-01-15. The `session` fixture removes the rows after the test.
    """

    def do_record(
        of_account: Account,
        kind: TransactionKind,
        amount: int,
        to: Account | None = None,
        arrives_as: int | None = None,
        *,
        on: datetime.date | None = None,
        description: str | None = None,
        category: Category | None = None,
    ) -> Transaction:
        transaction = Transaction(
            account_id=of_account.id,
            kind=kind,
            amount=amount,
            date=on or datetime.date(2027, 1, 15),
            description=description,
            category_id=None if category is None else category.id,
            counter_account_id=None if to is None else to.id,
            counter_amount=arrives_as,
            created_by=stored_ada.id,
        )
        session.add(transaction)
        session.flush()
        return transaction

    return do_record


@pytest.fixture
def new_expense(account: Account, stored_ada: StoredUser) -> Transaction:
    """Give a test an expense that is not in the database. The test can change it, and then write it.

    The expense obeys each rule of the table. Its account and its user are in the database.
    """
    return Transaction(
        account_id=account.id,
        kind=TransactionKind.EXPENSE,
        amount=1250,
        date=datetime.date(2027, 1, 15),
        created_by=stored_ada.id,
    )


@pytest.fixture
def new_transfer(account: Account, savings: Account, stored_ada: StoredUser) -> Transaction:
    """Give a test a transfer that is not in the database. The test can change it, and then write it.

    The money goes from the first account to the second one. The transfer obeys each rule of the
    table. Its two accounts and its user are in the database.
    """
    return Transaction(
        account_id=account.id,
        kind=TransactionKind.TRANSFER,
        amount=5000,
        date=datetime.date(2027, 1, 15),
        counter_account_id=savings.id,
        created_by=stored_ada.id,
    )


@pytest.fixture
def account_of_ada(
    account: Account, stored_ada: StoredUser, add_member: Callable[[Account, StoredUser, AccountRole], AccountMember]
) -> Account:
    """Give a test an account that is in the database, with the first user as its owner.

    The `session` fixture removes the rows after the test.
    """
    add_member(account, stored_ada, AccountRole.OWNER)
    return account


@pytest.fixture
def savings_of_ada(
    savings: Account, stored_ada: StoredUser, add_member: Callable[[Account, StoredUser, AccountRole], AccountMember]
) -> Account:
    """Give a test a second account that is in the database, with the first user as its owner.

    It has the same currency as the first one. The `session` fixture removes the rows after the test.
    """
    add_member(savings, stored_ada, AccountRole.OWNER)
    return savings


@pytest.fixture
def dollars_of_ada(
    dollars: Account, stored_ada: StoredUser, add_member: Callable[[Account, StoredUser, AccountRole], AccountMember]
) -> Account:
    """Give a test an account in a second currency that is in the database, with the first user as its owner.

    The `session` fixture removes the rows after the test.
    """
    add_member(dollars, stored_ada, AccountRole.OWNER)
    return dollars


@pytest.fixture
def transfer_of_ada(
    account_of_ada: Account, savings_of_ada: Account, record: Callable[..., Transaction]
) -> Transaction:
    """Give a test a transfer that is in the database: 50.00 from the first account to the second one.

    The first user is the owner of the two accounts, which have the same currency. The `session`
    fixture removes the rows after the test.
    """
    return record(account_of_ada, TransactionKind.TRANSFER, 5000, to=savings_of_ada)


@pytest.fixture
def transfer_to_dollars(
    account_of_ada: Account, dollars_of_ada: Account, record: Callable[..., Transaction]
) -> Transaction:
    """Give a test a transfer between two currencies that is in the database.

    50.00 leaves the first account, and the account in the second currency receives 54.00. The first
    user is the owner of the two accounts. The `session` fixture removes the rows after the test.
    """
    return record(account_of_ada, TransactionKind.TRANSFER, 5000, to=dollars_of_ada, arrives_as=5400)


@pytest.fixture
def transaction_service(session: Session, account_service: AccountService) -> TransactionService:
    """Give a test a transaction service. The `session` fixture removes its rows after the test."""
    return TransactionService(
        session,
        TransactionRepository(session),
        CategoryRepository(session),
        AccountRepository(session),
        account_service,
    )


@pytest.fixture
def transaction_service_with_removed_category(session: Session, account_service: AccountService) -> TransactionService:
    """Give a test a transaction service that finds, at its first search, a category that is not in the database.

    It acts as a request does when a parallel request deletes the category of its transaction.
    """
    return TransactionService(
        session,
        TransactionRepository(session),
        RemovedCategoryRepository(session),
        AccountRepository(session),
        account_service,
    )


@pytest.fixture
def transaction_service_with_removed_account(session: Session, account_service: AccountService) -> TransactionService:
    """Give a test a transaction service that loses the second account of a transfer.

    It acts as a request does when a parallel request deletes the account: after the read of a
    transfer, or after the search of the counter account of a new transfer.
    """
    return TransactionService(
        session,
        TransactionRepository(session),
        CategoryRepository(session),
        RemovedAccountRepository(session),
        account_service,
    )


@pytest.fixture
def two_owners() -> Iterator[tuple[uuid.UUID, uuid.UUID, uuid.UUID]]:
    """Put an account with two owners in the database, and give the ID of the account and of each owner.

    The rows are final, so each connection can see them. Use it for a test with two connections: the
    `session` fixture shows its rows to one connection only. This removes the rows after the test.
    """
    with Session(database.get_engine()) as setup:
        # Each run makes new values, so a row that a failed run left does not break the unique rules.
        owners = [
            StoredUser(issuer="https://parallel.example.com", subject=str(uuid.uuid4()), email=f"{uuid.uuid4()}@x.io")
            for _ in range(2)
        ]
        joint = Account(name="Joint", type=AccountType.CURRENT, currency="EUR")
        setup.add_all([*owners, joint])
        setup.flush()
        setup.add_all(AccountMember(account_id=joint.id, user_id=owner.id, role=AccountRole.OWNER) for owner in owners)
        setup.commit()
        account_id, first_id, second_id = joint.id, owners[0].id, owners[1].id
    yield account_id, first_id, second_id
    with Session(database.get_engine()) as cleanup:
        # The member rows go with the account.
        cleanup.execute(delete(Account).where(col(Account.id) == account_id))
        cleanup.execute(delete(StoredUser).where(col(StoredUser.id).in_([first_id, second_id])))
        cleanup.commit()


@pytest.fixture
def account_service(session: Session) -> AccountService:
    """Give a test an account service. The `session` fixture removes its rows after the test."""
    return AccountService(
        session,
        AccountRepository(session),
        AccountMemberRepository(session),
        UserRepository(session),
        TransactionRepository(session),
    )


@pytest.fixture
def late_account_service(session: Session) -> AccountService:
    """Give a test an account service that finds no member at its first search.

    It acts as the second of two parallel requests that add the same person does.
    """
    return AccountService(
        session,
        AccountRepository(session),
        LateAccountMemberRepository(session),
        UserRepository(session),
        TransactionRepository(session),
    )


@pytest.fixture
def parallel_account_service(
    two_owners: tuple[uuid.UUID, uuid.UUID, uuid.UUID],
) -> Iterator[Callable[[], AccountService]]:
    """Give a test a function that makes an account service with a session of its own, as a request has.

    Make two services, and use each one in a thread of its own. The two wait for each other between
    the read of the members and the write.

    This closes the sessions after the test. It needs `two_owners`, so the sessions close before that
    fixture removes its rows. An open session can hold a lock on the rows.
    """
    # A service that waits alone goes on after this time.
    meeting = threading.Barrier(2, timeout=0.5)
    sessions: list[Session] = []

    def make_parallel_account_service() -> AccountService:
        own_session = Session(database.get_engine())
        sessions.append(own_session)
        return AccountService(
            own_session,
            AccountRepository(own_session),
            MeetingAccountMemberRepository(own_session, meeting),
            UserRepository(own_session),
            TransactionRepository(own_session),
        )

    yield make_parallel_account_service
    for own_session in sessions:
        own_session.close()


@pytest.fixture
def removed_user(google_issuer: str) -> StoredUser:
    """Give a test a user who is not in the database, as after a delete of the row."""
    return StoredUser(issuer=google_issuer, subject="9999", email="nobody@example.com")


@pytest.fixture
def empty_schema(session: Session) -> str:
    """Make a schema with no objects, and give its name. The `session` fixture removes it after the test."""
    session.connection().execute(text("CREATE SCHEMA empty_schema"))
    return "empty_schema"


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Give a test a client that talks to the app."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def proxy(monkeypatch: pytest.MonkeyPatch) -> Iterator[SilentProxy]:
    """Point the app at a proxy in front of the database, with a new engine and short limits."""
    monkeypatch.setattr(database, "CONNECT_TIMEOUT_SECONDS", 2)  # The minimum of psycopg.
    monkeypatch.setattr(database, "ANSWER_TIMEOUT_SECONDS", 1)
    url = make_url(os.environ["DATABASE_URL"])
    assert url.host is not None

    with SilentProxy(url.host, url.port or 5432) as silent_proxy:
        proxy_url = url.set(host="127.0.0.1", port=silent_proxy.port)
        monkeypatch.setenv("DATABASE_URL", proxy_url.render_as_string(hide_password=False))
        # The `client` fixture can come first, and then the app has an engine for the real address.
        get_database_settings.cache_clear()
        database.get_engine.cache_clear()
        try:
            yield silent_proxy
        finally:
            database.get_engine().dispose()
            database.get_engine.cache_clear()
            get_database_settings.cache_clear()


@pytest.fixture
def google() -> FakeGoogle:
    """Give a test a fake Google that knows the client of the app."""
    settings = get_settings()
    return FakeGoogle(settings.google_client_id, settings.google_client_secret.get_secret_value())


@pytest.fixture
def browser(google: FakeGoogle, session: Session, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Give a test a browser for an app that talks to the fake Google.

    The app has one more route, which tells who is signed in.

    Each route of the app gets the session of the test. A route can commit, and the `session` fixture
    still removes the rows after the test.
    """
    # The default: the session cookie is for HTTPS only. The `google` fixture read the settings
    # before this line, so read them again.
    monkeypatch.delenv("SESSION_HTTPS_ONLY", raising=False)
    get_settings.cache_clear()
    test_app = create_app(Provider(google_config(get_settings()), transport=httpx2.MockTransport(google.handle)))

    # The app makes the operation ID from the tag, so the route needs one.
    @test_app.get("/who", tags=["test"])
    def who(user: Annotated[User, Depends(current_user)]) -> User:
        return user

    test_app.dependency_overrides[database.get_session] = lambda: session
    # The address is HTTPS, or the browser does not send the cookie back. Without `with`, the app
    # does not start, so it makes no engine of its own.
    return TestClient(test_app, base_url="https://testserver", follow_redirects=False)


@pytest.fixture
def sign_in(browser: TestClient, google: FakeGoogle) -> Callable[[], httpx2.Response]:
    """Give a test a function that does a full sign-in: the app, then Google, then the app again.

    The function returns the last answer of the app.
    """

    def do_sign_in() -> httpx2.Response:
        to_google = browser.get("/api/auth/google/login")
        back_to_the_app = urlsplit(google.sign_in(to_google.headers["location"]))
        return browser.get(f"{back_to_the_app.path}?{back_to_the_app.query}")

    return do_sign_in


@pytest.fixture
def sign_in_as_grace(
    browser: TestClient, google: FakeGoogle, sign_in: Callable[[], httpx2.Response]
) -> Callable[[], None]:
    """Give a test a function that signs the first person out, and signs a second person in."""

    def do_sign_in_as_grace() -> None:
        browser.post("/api/auth/google/logout")
        google.person.update({"sub": "google-user-2", "email": "grace@example.com", "name": "Grace Hopper"})
        sign_in()

    return do_sign_in_as_grace


@pytest.fixture
def sign_in_as_ada(
    browser: TestClient, google: FakeGoogle, sign_in: Callable[[], httpx2.Response]
) -> Callable[[], None]:
    """Give a test a function that signs the second person out, and signs the first person in again."""

    def do_sign_in_as_ada() -> None:
        browser.post("/api/auth/google/logout")
        google.person.update({"sub": "google-user-1", "email": "ada@example.com", "name": "Ada Lovelace"})
        sign_in()

    return do_sign_in_as_ada


@pytest.fixture
def sign_up_grace(
    browser: TestClient, sign_in_as_grace: Callable[[], None], sign_in_as_ada: Callable[[], None]
) -> Callable[[], dict[str, str]]:
    """Give a test a function that makes a second person a user, and then signs the first person in again.

    An owner can share an account only with a person who signed in before. The function returns the
    second person, as `/api/v1/me` gives her.
    """

    def do_sign_up_grace() -> dict[str, str]:
        sign_in_as_grace()
        # The first request of a person makes the row of the user.
        grace: dict[str, str] = browser.get("/api/v1/me").json()
        sign_in_as_ada()
        return grace

    return do_sign_up_grace


@pytest.fixture
def join_as_grace(
    browser: TestClient,
    session: Session,
    sign_in_as_grace: Callable[[], None],
    add_member: Callable[[Account, StoredUser, AccountRole], AccountMember],
) -> Callable[[str, AccountRole], None]:
    """Give a test a function that signs a second person in, and makes that person a member of an account.

    The function gets the ID of the account and the role of the person. It writes the member row, so
    the owner does not sign in again to add the person. The `session` fixture removes the row after the test.
    """

    def do_join_as_grace(account_id: str, role: AccountRole) -> None:
        sign_in_as_grace()
        grace = session.get(StoredUser, uuid.UUID(browser.get("/api/v1/me").json()["id"]))
        of_account = session.get(Account, uuid.UUID(account_id))
        assert grace is not None
        assert of_account is not None
        add_member(of_account, grace, role)

    return do_join_as_grace


@pytest.fixture(autouse=True)
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[EmailMessage]:
    """Put a fake sender in the place of the real one, so no test opens a connection to a mail server.

    The fake keeps each message of the test, in order, and this gives the list of them.
    """
    messages: list[EmailMessage] = []
    monkeypatch.setattr(mail, "sender", messages.append)
    return messages


@pytest.fixture
def no_mail_server(outbox: list[EmailMessage], monkeypatch: pytest.MonkeyPatch) -> None:
    """Put a sender that fails in the place of the fake one. It acts as the app does with no mail server."""

    def refuse(message: EmailMessage) -> None:
        raise ConnectionRefusedError("No mail server answers.")

    monkeypatch.setattr(mail, "sender", refuse)


@pytest.fixture
def user_id() -> uuid.UUID:
    """Give a test the ID of a user. The database has no row for it."""
    return uuid.uuid4()


@pytest.fixture
def error_app() -> FastAPI:
    """Give a test an app with one more route for each base error. Each route raises its error.

    Use a client without `with`. Then the app does not start, so the test needs no database.
    """
    test_app = create_app()

    # The app makes the operation ID from the tag, so each route needs one.
    @test_app.get("/not-found", tags=["test"])
    def not_found() -> None:
        raise NotFoundError("The thing is not there.")

    @test_app.get("/validation", tags=["test"])
    def validation() -> None:
        raise ValidationError("The input breaks a rule.")

    @test_app.get("/conflict", tags=["test"])
    def conflict() -> None:
        raise ConflictError("The thing is already there.")

    @test_app.get("/forbidden", tags=["test"])
    def forbidden() -> None:
        raise ForbiddenError("The person has no right to do this.")

    return test_app


@pytest.fixture
def smtp(monkeypatch: pytest.MonkeyPatch) -> FakeSmtp:
    """Give a test a fake mail server in the place of the SMTP client, so the test opens no connection."""
    fake_smtp = FakeSmtp()
    monkeypatch.setattr(smtplib, "SMTP", fake_smtp.connect)
    return fake_smtp


@pytest.fixture
def message() -> EmailMessage:
    """Give a test a complete message, which a sender can take."""
    email = EmailMessage()
    email["From"] = "stillwater@example.com"
    email["To"] = "ada@example.com"
    email["Subject"] = "A subject"
    email.set_content("A text.")
    return email


@pytest.fixture
def sample_email(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Add the templates of a sample email to the templates of the app, and give the name of the email.

    The email needs one value, `name`. The files are in a folder that pytest removes.
    """
    (tmp_path / "sample.txt").write_text("Hello {{ name }}.\n")
    (tmp_path / "sample.html").write_text(
        '{% extends "base.html" %}\n'
        '{% from "components.html" import paragraph %}\n'
        "{% block content %}{% call paragraph() %}Hello {{ name }}.{% endcall %}{% endblock %}\n"
    )
    templates_of_the_app = email_templates.environment.loader
    assert templates_of_the_app is not None
    both = jinja2.ChoiceLoader([jinja2.FileSystemLoader(tmp_path), templates_of_the_app])
    monkeypatch.setattr(email_templates.environment, "loader", both)
    return "sample"


@pytest.fixture
def tables() -> Iterator[tuple[Table, Table]]:
    """Make two tables with each kind of constraint, and remove them after the test."""

    class NamingParent(SQLModel, table=True):
        id: int | None = Field(default=None, primary_key=True)

    class NamingChild(SQLModel, table=True):
        __table_args__ = (
            UniqueConstraint("code", "parent_id"),
            CheckConstraint("code <> ''", name="code_not_empty"),
        )

        id: int | None = Field(default=None, primary_key=True)
        code: str = Field(unique=True)
        label: str = Field(index=True)
        parent_id: int = Field(foreign_key="namingparent.id")

    parent = SQLModel.metadata.tables["namingparent"]
    child = SQLModel.metadata.tables["namingchild"]
    yield parent, child
    SQLModel.metadata.remove(child)
    SQLModel.metadata.remove(parent)
