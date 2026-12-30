from fastapi import APIRouter

from app.api.routes import health

# All the routes of the backend are below /api. All the other paths are free for the frontend.
api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
