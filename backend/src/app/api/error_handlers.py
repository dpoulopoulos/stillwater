from collections.abc import Awaitable, Callable, Iterable, Mapping
from typing import cast

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from starlette.types import ExceptionHandler

from app.exceptions import (
    AccountActionForbiddenError,
    AccountNotFoundError,
    CategoryHasChildrenError,
    CategoryKindMismatchError,
    CategoryNameTakenError,
    CategoryNotFoundError,
    CategoryParentIsChildError,
    CategoryParentNotFoundError,
    ConflictError,
    EmailInUseError,
    EmailNotVerifiedError,
    ForbiddenError,
    LastOwnerError,
    MemberEmailNotFoundError,
    MemberExistsError,
    MemberNotFoundError,
    NotFoundError,
    ServiceError,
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
    ValidationError,
)

# A map tells the HTTP status of each error class.
type ExceptionMappings = Mapping[type[ServiceError], int]


def create_error_handler(status_code: int) -> Callable[[Request, ServiceError], Awaitable[JSONResponse]]:
    """Make a handler that turns an error into an answer with the given status."""

    async def handler(_: Request, error: ServiceError) -> JSONResponse:
        # The same shape as the errors of FastAPI, so a client reads each error the same way.
        return JSONResponse(status_code=status_code, content={"detail": error.message})

    return handler


def base_exception_mappings() -> dict[type[ServiceError], int]:
    """Give the status of each base error. A child of a base error gets the status of its parent."""
    return {
        NotFoundError: status.HTTP_404_NOT_FOUND,
        ValidationError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        ConflictError: status.HTTP_409_CONFLICT,
        ForbiddenError: status.HTTP_403_FORBIDDEN,
    }


def user_exception_mappings() -> dict[type[ServiceError], int]:
    """Give the status of each error of the users."""
    return {
        # The app knows who the person is, but does not let them in.
        EmailNotVerifiedError: status.HTTP_403_FORBIDDEN,
        EmailInUseError: status.HTTP_409_CONFLICT,
    }


def account_exception_mappings() -> dict[type[ServiceError], int]:
    """Give the status of each error of the accounts."""
    return {
        AccountNotFoundError: status.HTTP_404_NOT_FOUND,
        AccountActionForbiddenError: status.HTTP_403_FORBIDDEN,
        MemberEmailNotFoundError: status.HTTP_404_NOT_FOUND,
        MemberExistsError: status.HTTP_409_CONFLICT,
        MemberNotFoundError: status.HTTP_404_NOT_FOUND,
        LastOwnerError: status.HTTP_409_CONFLICT,
    }


def category_exception_mappings() -> dict[type[ServiceError], int]:
    """Give the status of each error of the categories."""
    return {
        CategoryNotFoundError: status.HTTP_404_NOT_FOUND,
        CategoryParentNotFoundError: status.HTTP_404_NOT_FOUND,
        CategoryKindMismatchError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        CategoryParentIsChildError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        CategoryNameTakenError: status.HTTP_409_CONFLICT,
        CategoryHasChildrenError: status.HTTP_409_CONFLICT,
    }


def transaction_exception_mappings() -> dict[type[ServiceError], int]:
    """Give the status of each error of the transactions."""
    return {
        TransactionNotFoundError: status.HTTP_404_NOT_FOUND,
        # The category is a value of the body. So the answer is not 404, which is for the thing of the path.
        TransactionCategoryNotOwnError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        TransactionCategoryKindMismatchError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        # The counter account is a value of the body too. But the person asks for an account, so the
        # answers are the same as for the account of the path: 404 and 403.
        TransferCounterAccountNotFoundError: status.HTTP_404_NOT_FOUND,
        TransferAccountForbiddenError: status.HTTP_403_FORBIDDEN,
        TransferSameAccountError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        TransferCounterAmountRequiredError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        TransferCounterAmountNotAllowedError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        TransferCategoryError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        TransactionCounterAmountError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    }


def add_error_handlers(app: FastAPI, mappings: Iterable[ExceptionMappings]) -> None:
    """Register one handler for each entry of each map."""
    for mapping in mappings:
        for error_class, status_code in mapping.items():
            # Starlette types a handler for `Exception`. This one gets only the class of its entry.
            app.add_exception_handler(error_class, cast(ExceptionHandler, create_error_handler(status_code)))
