import pytest

from app.exceptions import (
    AccountActionForbiddenError,
    AccountNotFoundError,
    ConflictError,
    EmailInUseError,
    ForbiddenError,
    LastOwnerError,
    MemberEmailNotFoundError,
    MemberExistsError,
    MemberNotFoundError,
    NotFoundError,
    ServiceError,
    ValidationError,
)


@pytest.mark.parametrize("error_class", [ServiceError, NotFoundError, ValidationError, ConflictError, ForbiddenError])
def test_an_error_has_a_message(error_class: type[ServiceError]) -> None:
    error = error_class("The thing is not correct.")

    assert error.message == "The thing is not correct."
    assert str(error) == "The thing is not correct."


@pytest.mark.parametrize("error_class", [NotFoundError, ValidationError, ConflictError, ForbiddenError])
def test_service_error_is_the_parent_of_each_error(error_class: type[ServiceError]) -> None:
    assert issubclass(error_class, ServiceError)


def test_an_account_that_is_not_found_is_a_thing_that_is_not_there() -> None:
    assert issubclass(AccountNotFoundError, NotFoundError)


def test_an_account_action_that_the_role_does_not_permit_is_an_action_with_no_right() -> None:
    assert issubclass(AccountActionForbiddenError, ForbiddenError)


def test_an_email_that_a_different_user_has_is_a_thing_that_is_already_there() -> None:
    assert issubclass(EmailInUseError, ConflictError)


def test_an_email_of_a_new_member_that_no_user_has_is_a_thing_that_is_not_there() -> None:
    assert issubclass(MemberEmailNotFoundError, NotFoundError)


def test_a_member_who_is_already_in_the_account_is_a_thing_that_is_already_there() -> None:
    assert issubclass(MemberExistsError, ConflictError)


def test_a_member_that_is_not_found_is_a_thing_that_is_not_there() -> None:
    assert issubclass(MemberNotFoundError, NotFoundError)


def test_an_account_that_loses_its_last_owner_is_a_conflict() -> None:
    assert issubclass(LastOwnerError, ConflictError)
