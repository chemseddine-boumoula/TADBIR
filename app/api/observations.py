"""Asset observation API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.persistence.session import get_db
from app.resources.service import ResourceService
from app.schemas.resources import ObservationListResponse

router = APIRouter(prefix="/observations", tags=["observations"])


@router.get("", response_model=ObservationListResponse, summary="List Asset Observations")
def list_observations(
    asset_id: int | None = Query(default=None, description="Filter by water asset ID"),
    variable: str | None = Query(default=None, description="Filter by variable name (e.g. storage)"),
    db: Session = Depends(get_db),
) -> ObservationListResponse:
    """List asset time-series observations with provenance and quality metadata."""
    return ResourceService(db).list_observations(asset_id=asset_id, variable=variable)
