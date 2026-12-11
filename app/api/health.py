"""Root health-check endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.persistence.session import check_db_health, get_db
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Health Check")
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Return service and database readiness status."""
    settings = get_settings()
    db_ok = check_db_health(db)
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        database="ok" if db_ok else "error",
    )
