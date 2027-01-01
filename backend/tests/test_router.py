from app.api.router import api_router, v1_router
from app.main import app


def test_data_routes_are_below_api_v1() -> None:
    # Clients outside the app use this path. A change here breaks them.
    assert api_router.prefix + v1_router.prefix == "/api/v1"


def test_each_route_has_a_tag() -> None:
    paths = app.openapi()["paths"]

    assert paths.keys() >= {
        "/api/health",
        "/api/v1/me",
        "/api/v1/accounts",
        "/api/v1/accounts/{account_id}",
        "/api/v1/categories",
        "/api/v1/categories/{category_id}",
        "/api/v1/accounts/{account_id}/transactions",
        "/api/v1/accounts/{account_id}/transactions/{transaction_id}",
        "/api/v1/transactions",
    }
    # The operation ID of a route comes from its first tag.
    without_tag = [
        f"{method.upper()} {path}"
        for path, operations in paths.items()
        for method, operation in operations.items()
        if not operation.get("tags")
    ]
    assert without_tag == []
