"""Overview API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.persistence.session import get_db
from app.resources.service import ResourceService
from app.schemas.overview import OverviewResponse

router = APIRouter(tags=["overview"])


@router.get("/overview", response_model=OverviewResponse, summary="National Overview")
def get_overview(
    layer: str = Query(default="coverage", description="Layer: coverage, storage, demand, or assets"),
    db: Session = Depends(get_db),
) -> OverviewResponse:
    """Return national totals and 69-wilaya overview for the requested layer."""
    return ResourceService(db).get_overview(layer=layer)
