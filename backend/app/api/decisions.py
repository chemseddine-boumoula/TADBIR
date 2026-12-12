"""Decision persistence API routes."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.decisions.service import DecisionService
from app.persistence.session import get_db
from app.schemas.decisions import DecisionCreateRequest, DecisionListResponse, DecisionResponse

router = APIRouter(prefix="/decisions", tags=["decisions"])


@router.post(
    "",
    response_model=DecisionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record Allocation Decision",
)
def create_decision(
    payload: DecisionCreateRequest,
    db: Session = Depends(get_db),
) -> DecisionResponse:
    """Persist an explicit human water-allocation decision."""
    return DecisionService(db).create_decision(payload)


@router.get(
    "",
    response_model=DecisionListResponse,
    summary="List Allocation Decisions",
)
def list_decisions(
    wilaya: str | None = Query(default=None, description="Optional wilaya code filter ('01'-'69')"),
    scenario_id: int | None = Query(default=None, description="Optional scenario ID filter"),
    allocation_run_id: int | None = Query(default=None, description="Optional allocation run ID filter"),
    decision_status: str | None = Query(default=None, description="Optional status filter"),
    db: Session = Depends(get_db),
) -> DecisionListResponse:
    """List persisted human decisions with optional filters."""
    return DecisionService(db).list_decisions(
        wilaya=wilaya,
        scenario_id=scenario_id,
        allocation_run_id=allocation_run_id,
        decision_status=decision_status,
    )


@router.get(
    "/{decision_id}",
    response_model=DecisionResponse,
    summary="Get Allocation Decision",
)
def get_decision(
    decision_id: int,
    db: Session = Depends(get_db),
) -> DecisionResponse:
    """Retrieve a single persisted decision by ID."""
    return DecisionService(db).get_decision(decision_id)
