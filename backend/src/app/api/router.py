from fastapi import APIRouter

from app.api.routes import accounts, categories, health, me, transactions

# The data routes. Scripts with an API token and the MCP server use them, so their paths are a promise.
# The version lets us change the API later and keep the old one alive.
# To add a data route, include its router here. Give the router a tag: the operation ID of a route
# comes from the tag and the name of its function.
v1_router = APIRouter(prefix="/v1")
v1_router.include_router(me.router)
v1_router.include_router(accounts.router)
v1_router.include_router(categories.router)
v1_router.include_router(transactions.router)
v1_router.include_router(transactions.list_router)

# All the routes of the backend are below /api. All the other paths are free for the frontend.
# The health route has no version: only the host checks it, so it is not part of the API.
api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(v1_router)
