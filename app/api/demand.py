"""Water-demand API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.demand.service import DemandService
from app.persistence.session import get_db
from app.schemas.demand import DemandResponse

router = APIRouter(prefix="/demand", tags=["demand"])


@router.get("", response_model=DemandResponse, summary="Get Wilaya Monthly Demand")
def get_demand(
    wilaya: str = Query(..., description="Wilaya code ('01'-'69')"),
    period_from: str | None = Query(default=None, alias="from", description="Start month YYYY-MM"),
    period_to: str | None = Query(default=None, alias="to", description="End month YYYY-MM"),
    db: Session = Depends(get_db),
) -> DemandResponse:
    """Return monthly water demand by sector for a wilaya and period range."""
    return DemandService(db).get_demand(
        wilaya=wilaya,
        period_from=period_from,
        period_to=period_to,
    )
