"""Pydantic schemas for water-allocation comparison and persisted runs."""

import math
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.core.constants import CANONICAL_VOLUME_UNIT, AllocationMethod, Sector
from app.schemas.common import SectorBreakdown, WilayaCode


class AllocationDemandsInput(BaseModel):
    """Sectoral demands input in Mm3 for allocation comparison."""

    industry: float = Field(default=0.0, ge=0.0)
    services: float = Field(default=0.0, ge=0.0)
    agriculture: float = Field(default=0.0, ge=0.0)

    @model_validator(mode="after")
    def _validate_finite(self) -> "AllocationDemandsInput":
        for sec in Sector:
            val = getattr(self, sec.value)
            if not math.isfinite(val):
                raise ValueError(f"demands_mm3.{sec.value} must be finite")
        return self

    def as_sector_dict(self) -> dict[Sector, float]:
        """Convert to canonical Sector->float mapping."""
        return {sec: float(getattr(self, sec.value)) for sec in Sector}


class AllocationCompareRequest(BaseModel):
    """Request payload for POST /api/v1/allocations/compare."""

    wilaya_code: WilayaCode | None = None
    scenario_id: int | None = None
    period_from: str | None = Field(default=None, description="Optional start month YYYY-MM")
    period_to: str | None = Field(default=None, description="Optional end month YYYY-MM")
    available_supply_mm3: float | None = Field(default=None, ge=0.0)
    demands_mm3: AllocationDemandsInput | None = None
    methods: list[AllocationMethod] = Field(
        default_factory=lambda: [
            AllocationMethod.PROPORTIONAL,
            AllocationMethod.STRICT_PRIORITY,
            AllocationMethod.OPTIMIZED,
        ]
    )
    priority_order: list[Sector] | None = None
    sector_weights: dict[Sector, float] | None = None
    min_delivered_mm3: dict[Sector, float] | None = None
    min_coverage_pct: dict[Sector, float] | None = None
    equity_weight: float = Field(default=0.5, ge=0.0)

    @model_validator(mode="after")
    def _validate_request(self) -> "AllocationCompareRequest":
        if not self.methods:
            raise ValueError("methods must contain at least one allocation method")
        self.methods = list(dict.fromkeys(self.methods))

        if self.available_supply_mm3 is not None and not math.isfinite(self.available_supply_mm3):
            raise ValueError("available_supply_mm3 must be finite")
        if not math.isfinite(self.equity_weight):
            raise ValueError("equity_weight must be finite")

        if self.priority_order is not None:
            if set(self.priority_order) != set(Sector) or len(self.priority_order) != len(Sector):
                raise ValueError("priority_order must contain each canonical sector exactly once")

        if self.sector_weights is not None:
            for sec, val in self.sector_weights.items():
                if not math.isfinite(val) or val < 0.0:
                    raise ValueError(f"sector_weights[{sec.value}] must be finite and >= 0")

        if self.min_delivered_mm3 is not None:
            for sec, val in self.min_delivered_mm3.items():
                if not math.isfinite(val) or val < 0.0:
                    raise ValueError(f"min_delivered_mm3[{sec.value}] must be finite and >= 0")

        if self.min_coverage_pct is not None:
            for sec, val in self.min_coverage_pct.items():
                if not math.isfinite(val) or val < 0.0 or val > 100.0:
                    raise ValueError(f"min_coverage_pct[{sec.value}] must be in [0, 100]")

        if (
            self.wilaya_code is None
            and self.scenario_id is None
            and (self.available_supply_mm3 is None or self.demands_mm3 is None)
        ):
            raise ValueError(
                "Provide wilaya_code, scenario_id, or both available_supply_mm3 and demands_mm3"
            )
        return self


class SectorAllocationItem(BaseModel):
    """Per-sector allocation breakdown for one method."""

    sector: Sector
    demand_mm3: float
    delivered_mm3: float
    unmet_mm3: float
    coverage_pct: float | None = None


class AllocationMethodComparisonItem(BaseModel):
    """Outcome summary for a single allocation method."""

    method: AllocationMethod
    feasible: bool
    supply_total_mm3: float
    total_demand_mm3: float
    total_delivered_mm3: float
    total_unmet_mm3: float
    worst_served_coverage_pct: float | None = None
    binding_constraints: list[str] = Field(default_factory=list)
    simulation_status: str
    sectors: dict[str, SectorAllocationItem]


class AllocationCompareResponse(BaseModel):
    """Response contract for POST /api/v1/allocations/compare and GET /api/v1/allocations/{id}."""

    allocation_run_id: int | None = None
    wilaya_code: WilayaCode | None = None
    scenario_id: int | None = None
    period_from: str | None = None
    period_to: str | None = None
    unit: str = CANONICAL_VOLUME_UNIT
    available_supply_mm3: float | None = None
    demands_mm3: SectorBreakdown | None = None
    missing_data: bool = False
    missing_fields: list[str] = Field(default_factory=list)
    methods_compared: list[AllocationMethod] = Field(default_factory=list)
    status_badges: list[str] = Field(default_factory=list)
    results: list[AllocationMethodComparisonItem] = Field(default_factory=list)
    created_at: datetime | None = None
