"""Scenario simulation API routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.persistence.session import get_db
from app.schemas.scenarios import ScenarioCreateRequest, ScenarioResponse
from app.simulation.service import ScenarioService

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.post(
    "",
    response_model=ScenarioResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Scenario",
)
def create_scenario(
    payload: ScenarioCreateRequest,
    db: Session = Depends(get_db),
) -> ScenarioResponse:
    """Create a new water-balance simulation scenario."""
    return ScenarioService(db).create_scenario(payload)


@router.post(
    "/{scenario_id}/run",
    response_model=ScenarioResponse,
    summary="Run Scenario Simulation",
)
def run_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
) -> ScenarioResponse:
    """Execute a persisted scenario and store monthly simulation outputs."""
    return ScenarioService(db).run_scenario(scenario_id)


@router.get(
    "/{scenario_id}",
    response_model=ScenarioResponse,
    summary="Get Scenario",
)
def get_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
) -> ScenarioResponse:
    """Retrieve a scenario definition and its simulation results."""
    return ScenarioService(db).get_scenario(scenario_id)
