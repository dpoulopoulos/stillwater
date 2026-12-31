import logging

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import select

from app.database import SessionDep

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health")
def health(session: SessionDep) -> dict[str, str]:
    """Report that the app is up and that the database answers."""
    try:
        session.exec(select(1))
    except SQLAlchemyError as error:
        logger.exception("The database check failed.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The database does not answer.",
        ) from error
    return {"status": "ok"}
