"""Water-allocation comparison API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.allocation.service import AllocationService
from app.persistence.session import get_db
from app.schemas.allocations import AllocationCompareRequest, AllocationCompareResponse

router = APIRouter(prefix="/allocations", tags=["allocations"])


@router.post(
    "/compare",
    response_model=AllocationCompareResponse,
    summary="Compare Allocation Methods",
)
def compare_allocations(
    payload: AllocationCompareRequest,
    db: Session = Depends(get_db),
) -> AllocationCompareResponse:
    """Compare deterministic allocation methods and persist the run when inputs are present."""
    return AllocationService(db).compare_and_persist(payload)


@router.get(
    "/{run_id}",
    response_model=AllocationCompareResponse,
    summary="Get Allocation Comparison Run",
)
def get_allocation_run(
    run_id: int,
    db: Session = Depends(get_db),
) -> AllocationCompareResponse:
    """Retrieve a persisted allocation comparison run."""
    return AllocationService(db).get_allocation_run(run_id)
