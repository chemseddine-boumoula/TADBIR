"""Pydantic schemas for decision creation and retrieval."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.constants import AllocationMethod
from app.schemas.common import WilayaCode

DecisionStatusLiteral = Literal["DRAFT", "APPROVED", "SUPERSEDED", "REJECTED"]


class DecisionCreateRequest(BaseModel):
    """Request payload for POST /api/v1/decisions."""

    wilaya_code: WilayaCode
    scenario_id: int | None = None
    allocation_run_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    chosen_method: AllocationMethod | None = None
    rationale: str = Field(min_length=1)
    decided_by: str = Field(min_length=1, max_length=120)
    decision_status: DecisionStatusLiteral = "APPROVED"
    effective_period_from: str | None = Field(default=None, description="Optional start month YYYY-MM")
    effective_period_to: str | None = Field(default=None, description="Optional end month YYYY-MM")

    @model_validator(mode="after")
    def _strip_and_validate_text(self) -> "DecisionCreateRequest":
        self.title = self.title.strip()
        self.rationale = self.rationale.strip()
        self.decided_by = self.decided_by.strip()
        if not self.title:
            raise ValueError("title cannot be blank")
        if not self.rationale:
            raise ValueError("rationale cannot be blank")
        if not self.decided_by:
            raise ValueError("decided_by cannot be blank")
        return self


class DecisionResponse(BaseModel):
    """Response contract for persisted human decision records."""

    id: int
    wilaya_code: WilayaCode
    scenario_id: int | None = None
    allocation_run_id: int | None = None
    title: str
    chosen_method: AllocationMethod | None = None
    rationale: str
    decided_by: str
    decision_status: str
    effective_period_from: str | None = None
    effective_period_to: str | None = None
    effective_period_start: date | None = None
    effective_period_end: date | None = None
    created_at: datetime


class DecisionListResponse(BaseModel):
    """Response contract for GET /api/v1/decisions."""

    total: int
    items: list[DecisionResponse]
