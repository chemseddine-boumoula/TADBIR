"""Decision persistence and retrieval orchestration service."""

from datetime import date

from sqlalchemy.orm import Session

from app.core.constants import AllocationMethod, validate_wilaya_code
from app.core.errors import NotFoundError, ValidationError
from app.core.periods import format_year_month, parse_year_month
from app.persistence.models import Decision
from app.persistence.repositories import (
    AllocationRepository,
    DecisionRepository,
    ScenarioRepository,
    WilayaRepository,
)
from app.schemas.decisions import (
    DecisionCreateRequest,
    DecisionListResponse,
    DecisionResponse,
)

VALID_DECISION_STATUSES = frozenset({"DRAFT", "APPROVED", "SUPERSEDED", "REJECTED"})


def _parse_optional_period_range(
    period_from: str | None,
    period_to: str | None,
) -> tuple[date | None, date | None]:
    if period_from is None and period_to is None:
        return None, None

    try:
        start_bounds = parse_year_month(period_from or period_to)  # type: ignore[arg-type]
    except ValueError as exc:
        raise ValidationError(
            message="Invalid effective period format",
            details=[{"field": "effective_period_from", "issue": str(exc)}],
        ) from exc

    try:
        end_bounds = parse_year_month(period_to or period_from)  # type: ignore[arg-type]
    except ValueError as exc:
        raise ValidationError(
            message="Invalid effective period format",
            details=[{"field": "effective_period_to", "issue": str(exc)}],
        ) from exc

    if end_bounds[1] < start_bounds[0]:
        raise ValidationError(
            message="Invalid effective period range",
            details=[{"field": "effective_period_to", "issue": "must be >= effective_period_from"}],
        )
    return start_bounds[0], end_bounds[1]


class DecisionService:
    """Service orchestrating creation, listing, and retrieval of human decisions."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.decision_repo = DecisionRepository(db)
        self.wilaya_repo = WilayaRepository(db)
        self.scenario_repo = ScenarioRepository(db)
        self.allocation_repo = AllocationRepository(db)

    def create_decision(self, payload: DecisionCreateRequest) -> DecisionResponse:
        """Validate references and persist an explicit human water-allocation decision."""
        if self.wilaya_repo.get_by_code(payload.wilaya_code) is None:
            raise NotFoundError(
                message=f"Wilaya {payload.wilaya_code} not found",
                details=[{"field": "wilaya_code", "issue": "wilaya not loaded in database"}],
            )

        if payload.scenario_id is not None and self.scenario_repo.get(payload.scenario_id) is None:
            raise NotFoundError(
                message=f"Scenario {payload.scenario_id} not found",
                details=[{"field": "scenario_id", "issue": "scenario not found"}],
            )

        if payload.allocation_run_id is not None and self.allocation_repo.get(payload.allocation_run_id) is None:
            raise NotFoundError(
                message=f"AllocationRun {payload.allocation_run_id} not found",
                details=[{"field": "allocation_run_id", "issue": "allocation run not found"}],
            )

        eff_start, eff_end = _parse_optional_period_range(
            payload.effective_period_from,
            payload.effective_period_to,
        )

        decision = Decision(
            wilaya_code=payload.wilaya_code,
            scenario_id=payload.scenario_id,
            allocation_run_id=payload.allocation_run_id,
            title=payload.title,
            chosen_method=payload.chosen_method.value if payload.chosen_method is not None else None,
            rationale=payload.rationale,
            decided_by=payload.decided_by,
            decision_status=payload.decision_status,
            effective_period_start=eff_start,
            effective_period_end=eff_end,
        )
        self.decision_repo.add(decision)
        self.db.commit()
        self.db.refresh(decision)
        return self._to_response(decision)

    def list_decisions(
        self,
        *,
        wilaya: str | None = None,
        scenario_id: int | None = None,
        allocation_run_id: int | None = None,
        decision_status: str | None = None,
    ) -> DecisionListResponse:
        """List persisted decisions with optional wilaya, scenario, run, or status filters."""
        clean_wilaya: str | None = None
        if wilaya is not None:
            try:
                clean_wilaya = validate_wilaya_code(wilaya)
            except ValueError as exc:
                raise ValidationError(
                    message="Invalid wilaya code",
                    details=[{"field": "wilaya", "issue": str(exc)}],
                ) from exc

        if decision_status is not None and decision_status not in VALID_DECISION_STATUSES:
            raise ValidationError(
                message="Invalid decision status filter",
                details=[
                    {
                        "field": "decision_status",
                        "issue": f"must be one of {sorted(VALID_DECISION_STATUSES)}",
                    }
                ],
            )

        rows = self.decision_repo.list_filtered(
            wilaya_code=clean_wilaya,
            scenario_id=scenario_id,
            allocation_run_id=allocation_run_id,
            decision_status=decision_status,
        )
        items = [self._to_response(row) for row in rows]
        return DecisionListResponse(total=len(items), items=items)

    def get_decision(self, decision_id: int) -> DecisionResponse:
        """Fetch a single persisted decision by ID."""
        decision = self.decision_repo.get(decision_id)
        if decision is None:
            raise NotFoundError(
                message=f"Decision {decision_id} not found",
                details=[{"field": "id", "issue": "decision not found"}],
            )
        return self._to_response(decision)

    @staticmethod
    def _to_response(row: Decision) -> DecisionResponse:
        return DecisionResponse(
            id=row.id,
            wilaya_code=row.wilaya_code,
            scenario_id=row.scenario_id,
            allocation_run_id=row.allocation_run_id,
            title=row.title,
            chosen_method=AllocationMethod(row.chosen_method) if row.chosen_method else None,
            rationale=row.rationale,
            decided_by=row.decided_by,
            decision_status=row.decision_status,
            effective_period_from=(
                format_year_month(row.effective_period_start) if row.effective_period_start else None
            ),
            effective_period_to=(
                format_year_month(row.effective_period_end) if row.effective_period_end else None
            ),
            effective_period_start=row.effective_period_start,
            effective_period_end=row.effective_period_end,
            created_at=row.created_at,
        )
