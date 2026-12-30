from app.api.router import api_router, v1_router


def test_data_routes_are_below_api_v1() -> None:
    # Clients outside the app use this path. A change here breaks them.
    assert api_router.prefix + v1_router.prefix == "/api/v1"
