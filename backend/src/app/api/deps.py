"""The dependencies of the routes. A route asks for a service here, and never makes one itself."""

from typing import Annotated

import fastgate
from fastapi import BackgroundTasks, Depends

from app.database import SessionDep
from app.models.user import User
from app.repositories.account import AccountRepository
from app.repositories.account_member import AccountMemberRepository
from app.repositories.category import CategoryRepository
from app.repositories.transaction import TransactionRepository
from app.repositories.user import UserRepository
from app.services.account import AccountService
from app.services.category import CategoryService
from app.services.transaction import TransactionService
from app.services.user import UserService


def get_user_repository(session: SessionDep) -> UserRepository:
    """Give a user repository that uses the session of the request."""
    return UserRepository(session)


UserRepositoryDep = Annotated[UserRepository, Depends(get_user_repository)]


def get_category_repository(session: SessionDep) -> CategoryRepository:
    """Give a category repository that uses the session of the request."""
    return CategoryRepository(session)


CategoryRepositoryDep = Annotated[CategoryRepository, Depends(get_category_repository)]


def get_user_service(
    session: SessionDep,
    user_repository: UserRepositoryDep,
    category_repository: CategoryRepositoryDep,
    background_tasks: BackgroundTasks,
) -> UserService:
    """Give a user service that uses the session and the background tasks of the request."""
    return UserService(session, user_repository, category_repository, background_tasks)


UserServiceDep = Annotated[UserService, Depends(get_user_service)]


def get_current_user(
    signed_in: Annotated[fastgate.User, Depends(fastgate.current_user)], user_service: UserServiceDep
) -> User:
    """Give the row of the signed-in person. The first request of a person makes the row.

    fastgate has no hook that runs after the sign-in, so the row is made here.

    The answer is 401 when nobody is signed in, and 403 when the sign-in gave no verified email.
    The answer is 409 when a different user has the email of the sign-in.
    """
    return user_service.get_or_create(signed_in)


# Each route that needs the user asks for this, and not for the user of fastgate.
CurrentUser = Annotated[User, Depends(get_current_user)]


def get_account_repository(session: SessionDep) -> AccountRepository:
    """Give an account repository that uses the session of the request."""
    return AccountRepository(session)


AccountRepositoryDep = Annotated[AccountRepository, Depends(get_account_repository)]


def get_account_member_repository(session: SessionDep) -> AccountMemberRepository:
    """Give an account member repository that uses the session of the request."""
    return AccountMemberRepository(session)


AccountMemberRepositoryDep = Annotated[AccountMemberRepository, Depends(get_account_member_repository)]


def get_transaction_repository(session: SessionDep) -> TransactionRepository:
    """Give a transaction repository that uses the session of the request."""
    return TransactionRepository(session)


TransactionRepositoryDep = Annotated[TransactionRepository, Depends(get_transaction_repository)]


def get_account_service(
    session: SessionDep,
    account_repository: AccountRepositoryDep,
    account_member_repository: AccountMemberRepositoryDep,
    user_repository: UserRepositoryDep,
    transaction_repository: TransactionRepositoryDep,
) -> AccountService:
    """Give an account service that uses the session of the request."""
    return AccountService(
        session, account_repository, account_member_repository, user_repository, transaction_repository
    )


AccountServiceDep = Annotated[AccountService, Depends(get_account_service)]


def get_category_service(session: SessionDep, category_repository: CategoryRepositoryDep) -> CategoryService:
    """Give a category service that uses the session of the request."""
    return CategoryService(session, category_repository)


CategoryServiceDep = Annotated[CategoryService, Depends(get_category_service)]


def get_transaction_service(
    session: SessionDep,
    transaction_repository: TransactionRepositoryDep,
    category_repository: CategoryRepositoryDep,
    account_repository: AccountRepositoryDep,
    account_service: AccountServiceDep,
) -> TransactionService:
    """Give a transaction service that uses the session of the request."""
    return TransactionService(session, transaction_repository, category_repository, account_repository, account_service)


TransactionServiceDep = Annotated[TransactionService, Depends(get_transaction_service)]
