from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import DatabaseUnavailable, get_db
from app.schemas.system import DatabaseFailure, DatabaseReady, HealthResponse, WelcomeResponse

router = APIRouter(tags=["System"])


@router.get("/health/db", responses={503: {"model": DatabaseFailure}})
def database_health(db: Session = Depends(get_db, scope="function")) -> DatabaseReady:
    """Check that the application can query PostgreSQL."""
    if db.scalar(text("SELECT 1")) != 1:
        raise DatabaseUnavailable()
    return DatabaseReady()


@router.get("/")
def welcome(request: Request) -> WelcomeResponse:
    return WelcomeResponse(
        message=f"Welcome to {request.app.title} API", version=request.app.version
    )


@router.get("/health")
def health(request: Request) -> HealthResponse:
    """Report application liveness only. No external services are checked."""
    return application_health(request)


def application_health(request: Request) -> HealthResponse:
    return HealthResponse(
        status="healthy", service=request.app.title, version=request.app.version
    )
