"""Pydantic schemas for scenario creation, execution, and result retrieval."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.constants import CANONICAL_VOLUME_UNIT, InflowCase, Sector
from app.schemas.common import WilayaCode


class ScenarioCreateRequest(BaseModel):
    """Request payload for POST /api/v1/scenarios."""

    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    scope_type: Literal["wilaya", "group", "national"]
    wilaya_codes: list[WilayaCode] = Field(default_factory=list)
    period_from: str = Field(description="Start month YYYY-MM")
    period_to: str = Field(description="End month YYYY-MM")
    inflow_case: InflowCase = InflowCase.CENTRAL
    sector_demand_pct_changes: dict[Sector, float] = Field(default_factory=dict)
    loss_fraction: float = Field(default=0.15, ge=0.0, le=1.0)
    extra_supply_mm3: float = Field(default=0.0, ge=0.0)
    supply_cut_mm3: float = Field(default=0.0, ge=0.0)
    dataset_file_id: int | None = None
    ai_inference_id: int | None = None

    @model_validator(mode="after")
    def _validate_scope_and_pcts(self) -> "ScenarioCreateRequest":
        if self.scope_type == "wilaya" and len(self.wilaya_codes) != 1:
            raise ValueError("scope_type='wilaya' requires exactly 1 wilaya_code")
        if self.scope_type == "group" and len(self.wilaya_codes) < 1:
            raise ValueError("scope_type='group' requires at least 1 wilaya_code")
        for sec, pct in self.sector_demand_pct_changes.items():
            if pct < -100.0:
                raise ValueError(f"sector_demand_pct_changes[{sec.value}] cannot be below -100%")
        return self


class ScenarioBalanceSummary(BaseModel):
    """Summary totals for baseline or scenario."""

    total_supply_mm3: float | None = None
    total_demand_mm3: float | None = None
    total_shortage_mm3: float | None = None
    end_storage_mm3: float | None = None
    coverage_pct: float | None = None


class StorageRangeSummary(BaseModel):
    """Low/central/high end-of-horizon storage envelope."""

    low_end_mm3: float | None = None
    central_end_mm3: float | None = None
    high_end_mm3: float | None = None


class ShortageSummary(BaseModel):
    """Cumulative shortage comparison."""

    total_shortage_mm3: float | None = None
    baseline_shortage_mm3: float | None = None
    delta_shortage_mm3: float | None = None


class SectorEffect(BaseModel):
    """Baseline vs. scenario sector demand comparison."""

    baseline_mm3: float
    scenario_mm3: float
    delta_mm3: float
    pct_change: float


class DepletionWindowSummary(BaseModel):
    """Depletion window estimate when storage drawdown is calculable."""

    months: int | None = None
    calculable: bool


class ScenarioProvenance(BaseModel):
    """Data lineage and missing-data transparency for a scenario run."""

    source_ids: list[int] = Field(default_factory=list)
    dataset_file_id: int | None = None
    ai_inference_id: int | None = None
    wilayas_covered: list[str] = Field(default_factory=list)
    wilayas_missing_data: list[str] = Field(default_factory=list)
    note: str | None = None


class ScenarioMonthlyPoint(BaseModel):
    """Single simulated month inside ScenarioRunOutput."""

    period: str
    period_start: date
    period_end: date
    baseline_supply_mm3: float | None = None
    baseline_demand_mm3: float | None = None
    baseline_storage_mm3: float | None = None
    scenario_supply_mm3: float | None = None
    scenario_demand_mm3: float | None = None
    scenario_storage_mm3: float | None = None
    storage_low_mm3: float | None = None
    storage_central_mm3: float | None = None
    storage_high_mm3: float | None = None
    shortage_mm3: float | None = None
    coverage_pct: float | None = None
    industry_demand_mm3: float | None = None
    services_demand_mm3: float | None = None
    agriculture_demand_mm3: float | None = None


class ScenarioRunOutput(BaseModel):
    """Structured simulation results returned on run and get."""

    unit: str = CANONICAL_VOLUME_UNIT
    baseline: ScenarioBalanceSummary
    scenario: ScenarioBalanceSummary
    storage_range: StorageRangeSummary
    shortage: ShortageSummary
    sector_effects: dict[str, SectorEffect] = Field(default_factory=dict)
    depletion_window: DepletionWindowSummary
    data_provenance: ScenarioProvenance
    status_badges: list[str] = Field(default_factory=list)
    monthly: list[ScenarioMonthlyPoint] = Field(default_factory=list)


class ScenarioResponse(BaseModel):
    """Response contract for POST /scenarios, POST /scenarios/{id}/run, GET /scenarios/{id}."""

    id: int
    name: str
    description: str | None = None
    scope_type: str
    scope_wilayas: list[str] = Field(default_factory=list)
    period_from: str
    period_to: str
    inflow_case: InflowCase
    sector_demand_pct_changes: dict[str, float] = Field(default_factory=dict)
    loss_fraction: float
    extra_supply_mm3: float
    supply_cut_mm3: float
    dataset_file_id: int | None = None
    ai_inference_id: int | None = None
    run_status: str
    created_at: datetime
    updated_at: datetime
    results: ScenarioRunOutput | None = None
