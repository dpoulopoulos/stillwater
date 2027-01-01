import pytest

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


def test_a_category_that_is_not_found_is_a_thing_that_is_not_there() -> None:
    assert issubclass(CategoryNotFoundError, NotFoundError)


def test_a_parent_of_a_new_category_that_is_not_found_is_a_thing_that_is_not_there() -> None:
    assert issubclass(CategoryParentNotFoundError, NotFoundError)


def test_a_child_with_a_different_kind_than_its_parent_is_an_input_that_breaks_a_rule() -> None:
    assert issubclass(CategoryKindMismatchError, ValidationError)


def test_a_parent_that_is_a_child_is_an_input_that_breaks_a_rule() -> None:
    assert issubclass(CategoryParentIsChildError, ValidationError)


def test_a_category_name_that_a_sibling_has_is_a_thing_that_is_already_there() -> None:
    assert issubclass(CategoryNameTakenError, ConflictError)


def test_a_delete_of_a_category_that_has_children_is_a_conflict() -> None:
    assert issubclass(CategoryHasChildrenError, ConflictError)


def test_a_transaction_that_is_not_found_is_a_thing_that_is_not_there() -> None:
    assert issubclass(TransactionNotFoundError, NotFoundError)


def test_a_category_of_a_transaction_that_the_person_does_not_have_is_an_input_that_breaks_a_rule() -> None:
    assert issubclass(TransactionCategoryNotOwnError, ValidationError)


def test_a_category_with_a_different_kind_than_its_transaction_is_an_input_that_breaks_a_rule() -> None:
    assert issubclass(TransactionCategoryKindMismatchError, ValidationError)


def test_a_counter_account_that_is_not_found_is_a_thing_that_is_not_there() -> None:
    assert issubclass(TransferCounterAccountNotFoundError, NotFoundError)


def test_a_transfer_with_no_right_to_write_in_its_other_account_is_an_action_with_no_right() -> None:
    assert issubclass(TransferAccountForbiddenError, ForbiddenError)


@pytest.mark.parametrize(
    "error_class",
    [
        TransferSameAccountError,
        TransferCounterAmountRequiredError,
        TransferCounterAmountNotAllowedError,
        TransferCategoryError,
        TransactionCounterAmountError,
    ],
)
def test_a_value_that_breaks_a_rule_of_the_transfers_is_an_input_that_breaks_a_rule(
    error_class: type[ServiceError],
) -> None:
    assert issubclass(error_class, ValidationError)
