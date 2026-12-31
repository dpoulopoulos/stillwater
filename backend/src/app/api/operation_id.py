from fastapi.routing import APIRoute


def operation_id(route: APIRoute) -> str:
    """Make the operation ID of a route from its first tag and its name, for example `users-me`.

    The API client of the frontend makes the name of a function from this ID. The ID of FastAPI
    has the path and the method in it, and the name is then long.
    """
    if not route.tags:
        raise ValueError(f"The route `{route.name}` has no tag. The operation ID comes from the first tag.")
    return f"{route.tags[0]}-{route.name}"
