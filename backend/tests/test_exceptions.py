import pytest

from app.exceptions import ConflictError, NotFoundError, ServiceError, ValidationError


@pytest.mark.parametrize("error_class", [ServiceError, NotFoundError, ValidationError, ConflictError])
def test_an_error_has_a_message(error_class: type[ServiceError]) -> None:
    error = error_class("The thing is not correct.")

    assert error.message == "The thing is not correct."
    assert str(error) == "The thing is not correct."


@pytest.mark.parametrize("error_class", [NotFoundError, ValidationError, ConflictError])
def test_service_error_is_the_parent_of_each_error(error_class: type[ServiceError]) -> None:
    assert issubclass(error_class, ServiceError)
