import pytest
from fastapi import APIRouter

from app.api.operation_id import operation_id
from app.main import app


def test_the_operation_id_of_the_me_route_is_the_tag_and_the_name() -> None:
    # The API client of the frontend makes the function name `usersMe` from this ID.
    assert app.openapi()["paths"]["/api/v1/me"]["get"]["operationId"] == "users-me"


def test_no_operation_id_has_the_path_or_the_method() -> None:
    operation_ids = {
        operation["operationId"] for operations in app.openapi()["paths"].values() for operation in operations.values()
    }

    # The sign-in routes are not in the schema.
    assert operation_ids == {
        "health-check",
        "users-me",
        "accounts-create",
        "accounts-list_all",
        "accounts-get",
        "accounts-update",
        "accounts-delete",
        "accounts-list_members",
        "accounts-add_member",
        "accounts-update_member",
        "accounts-remove_member",
        "categories-list_all",
        "categories-create",
        "categories-update",
        "categories-delete",
        "transactions-create",
        "transactions-get",
        "transactions-update",
        "transactions-delete",
        "transactions-list_all",
    }


def test_a_route_without_a_tag_gets_no_operation_id() -> None:
    router = APIRouter(generate_unique_id_function=operation_id)

    with pytest.raises(ValueError, match="The route `orphan` has no tag."):

        @router.get("/orphan")
        def orphan() -> None: ...
