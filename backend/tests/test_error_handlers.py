from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.error_handlers import (
    account_exception_mappings,
    add_error_handlers,
    base_exception_mappings,
    category_exception_mappings,
    transaction_exception_mappings,
    user_exception_mappings,
)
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


@pytest.mark.parametrize(
    ("path", "status_code", "message"),
    [
        ("/not-found", 404, "The thing is not there."),
        ("/validation", 422, "The input breaks a rule."),
        ("/conflict", 409, "The thing is already there."),
        ("/forbidden", 403, "The person has no right to do this."),
    ],
)
def test_a_base_error_gives_its_status_and_its_message(
    error_app: FastAPI, path: str, status_code: int, message: str
) -> None:
    response = TestClient(error_app).get(path)

    assert response.status_code == status_code
    assert response.json() == {"detail": message}


def test_base_errors_map_to_their_statuses() -> None:
    assert base_exception_mappings() == {
        NotFoundError: 404,
        ValidationError: 422,
        ConflictError: 409,
        ForbiddenError: 403,
    }


def test_a_child_of_a_base_error_gives_the_status_of_its_parent(error_app: FastAPI) -> None:
    class NoteNotFoundError(NotFoundError):
        pass

    @error_app.get("/note-not-found", tags=["test"])
    def note_not_found() -> None:
        raise NoteNotFoundError("The note is not there.")

    response = TestClient(error_app).get("/note-not-found")

    assert response.status_code == 404
    assert response.json() == {"detail": "The note is not there."}


def test_a_new_error_needs_only_a_new_map_entry(error_app: FastAPI) -> None:
    class NoteLockedError(ServiceError):
        pass

    add_error_handlers(error_app, [{NoteLockedError: 423}])

    @error_app.get("/note-locked", tags=["test"])
    def note_locked() -> None:
        raise NoteLockedError("The note is locked.")

    response = TestClient(error_app).get("/note-locked")

    assert response.status_code == 423
    assert response.json() == {"detail": "The note is locked."}


def test_user_errors_map_to_their_statuses() -> None:
    assert user_exception_mappings() == {EmailNotVerifiedError: 403, EmailInUseError: 409}


def test_a_sign_in_with_no_verified_email_gives_403_and_a_clear_message(error_app: FastAPI) -> None:
    @error_app.get("/email-not-verified", tags=["test"])
    def email_not_verified() -> None:
        raise EmailNotVerifiedError()

    response = TestClient(error_app).get("/email-not-verified")

    assert response.status_code == 403
    assert response.json() == {"detail": EmailNotVerifiedError().message}
    assert "no verified email address" in response.json()["detail"]


def test_an_email_that_a_different_user_has_gives_409_and_a_clear_message(error_app: FastAPI) -> None:
    @error_app.get("/email-in-use", tags=["test"])
    def email_in_use() -> None:
        raise EmailInUseError()

    response = TestClient(error_app).get("/email-in-use")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "A different user of Stillwater already has the email address of this sign-in."
    }


def test_account_errors_map_to_their_statuses() -> None:
    assert account_exception_mappings() == {
        AccountNotFoundError: 404,
        AccountActionForbiddenError: 403,
        MemberEmailNotFoundError: 404,
        MemberExistsError: 409,
        MemberNotFoundError: 404,
        LastOwnerError: 409,
    }


def test_an_account_that_is_not_found_gives_404_and_a_clear_message(error_app: FastAPI) -> None:
    @error_app.get("/account-not-found", tags=["test"])
    def account_not_found() -> None:
        raise AccountNotFoundError()

    response = TestClient(error_app).get("/account-not-found")

    assert response.status_code == 404
    assert response.json() == {"detail": "There is no account with this ID."}


def test_an_account_action_that_the_role_does_not_permit_gives_403_and_a_clear_message(error_app: FastAPI) -> None:
    @error_app.get("/account-action-forbidden", tags=["test"])
    def account_action_forbidden() -> None:
        raise AccountActionForbiddenError()

    response = TestClient(error_app).get("/account-action-forbidden")

    assert response.status_code == 403
    assert response.json() == {"detail": "Your role in this account does not permit this action."}


def test_an_email_of_a_new_member_that_no_user_has_gives_404_and_a_clear_message(error_app: FastAPI) -> None:
    @error_app.get("/member-email-not-found", tags=["test"])
    def member_email_not_found() -> None:
        raise MemberEmailNotFoundError()

    response = TestClient(error_app).get("/member-email-not-found")

    assert response.status_code == 404
    assert response.json() == {"detail": "Nobody with this email has signed in to Stillwater."}


def test_a_member_who_is_already_in_the_account_gives_409_and_a_clear_message(error_app: FastAPI) -> None:
    @error_app.get("/member-exists", tags=["test"])
    def member_exists() -> None:
        raise MemberExistsError()

    response = TestClient(error_app).get("/member-exists")

    assert response.status_code == 409
    assert response.json() == {"detail": "This person is already a member of the account."}


def test_a_member_that_is_not_found_gives_404_and_a_clear_message(error_app: FastAPI) -> None:
    @error_app.get("/member-not-found", tags=["test"])
    def member_not_found() -> None:
        raise MemberNotFoundError()

    response = TestClient(error_app).get("/member-not-found")

    assert response.status_code == 404
    assert response.json() == {"detail": "The account has no member with this ID."}


def test_an_account_that_loses_its_last_owner_gives_409_and_a_clear_message(error_app: FastAPI) -> None:
    @error_app.get("/last-owner", tags=["test"])
    def last_owner() -> None:
        raise LastOwnerError()

    response = TestClient(error_app).get("/last-owner")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "An account must have one owner or more. Make a different member an owner first."
    }


def test_category_errors_map_to_their_statuses() -> None:
    assert category_exception_mappings() == {
        CategoryNotFoundError: 404,
        CategoryParentNotFoundError: 404,
        CategoryKindMismatchError: 422,
        CategoryParentIsChildError: 422,
        CategoryNameTakenError: 409,
        CategoryHasChildrenError: 409,
    }


@pytest.mark.parametrize(
    ("error_class", "status_code", "message"),
    [
        (CategoryNotFoundError, 404, "There is no category with this ID."),
        (CategoryParentNotFoundError, 404, "There is no category with the ID of the parent."),
        (CategoryKindMismatchError, 422, "A child must have the kind of its parent."),
        (CategoryParentIsChildError, 422, "The parent is a child of a different category. A child cannot be a parent."),
        (CategoryNameTakenError, 409, "A category with this name is already there. Give a different name."),
        (CategoryHasChildrenError, 409, "This category has children. Delete its children first."),
    ],
)
def test_a_category_error_gives_its_status_and_a_clear_message(
    error_app: FastAPI, error_class: Callable[[], ServiceError], status_code: int, message: str
) -> None:
    @error_app.get("/category-error", tags=["test"])
    def category_error() -> None:
        raise error_class()

    response = TestClient(error_app).get("/category-error")

    assert response.status_code == status_code
    assert response.json() == {"detail": message}


def test_transaction_errors_map_to_their_statuses() -> None:
    assert transaction_exception_mappings() == {
        TransactionNotFoundError: 404,
        TransactionCategoryNotOwnError: 422,
        TransactionCategoryKindMismatchError: 422,
        TransferCounterAccountNotFoundError: 404,
        TransferAccountForbiddenError: 403,
        TransferSameAccountError: 422,
        TransferCounterAmountRequiredError: 422,
        TransferCounterAmountNotAllowedError: 422,
        TransferCategoryError: 422,
        TransactionCounterAmountError: 422,
    }


@pytest.mark.parametrize(
    ("error_class", "status_code", "message"),
    [
        (TransactionNotFoundError, 404, "The account has no transaction with this ID."),
        (TransactionCategoryNotOwnError, 422, "You have no category with this ID. Use one of your own categories."),
        (
            TransactionCategoryKindMismatchError,
            422,
            "The category must have the kind of the transaction: an expense category for an expense, "
            "and an income category for an income.",
        ),
        (TransferCounterAccountNotFoundError, 404, "There is no counter account with this ID."),
        (
            TransferAccountForbiddenError,
            403,
            "You need the right to write in the two accounts of a transfer. You do not have it in the other account.",
        ),
        (TransferSameAccountError, 422, "The counter account of a transfer must be a different account."),
        (
            TransferCounterAmountRequiredError,
            422,
            "The two accounts have different currencies. Give the amount that the counter account receives "
            "in `counter_amount`.",
        ),
        (
            TransferCounterAmountNotAllowedError,
            422,
            "The two accounts have the same currency, so the transfer has no counter amount.",
        ),
        (TransferCategoryError, 422, "A transfer has no category."),
        (TransactionCounterAmountError, 422, "Only a transfer has a counter amount."),
    ],
)
def test_a_transaction_error_gives_its_status_and_a_clear_message(
    error_app: FastAPI, error_class: Callable[[], ServiceError], status_code: int, message: str
) -> None:
    @error_app.get("/transaction-error", tags=["test"])
    def transaction_error() -> None:
        raise error_class()

    response = TestClient(error_app).get("/transaction-error")

    assert response.status_code == status_code
    assert response.json() == {"detail": message}
