"""Pydantic schemas for national overview endpoint."""

from pydantic import BaseModel, Field

from app.core.constants import CANONICAL_VOLUME_UNIT
from app.schemas.common import WilayaCode


class NationalOverviewTotals(BaseModel):
    """National metrics computed over unique assets without double counting."""

    unique_asset_count: int
    total_hosted_capacity_mm3: float
    total_hosted_storage_mm3: float
    total_served_volume_mm3: float
    total_latest_demand_mm3: float
    national_coverage_pct: float | None = None
    total_transfer_gross_mm3: float
    total_transfer_loss_mm3: float
    wilayas_total: int
    wilayas_with_data: int
    wilayas_missing_data: int


class OverviewWilayaItem(BaseModel):
    """Per-wilaya overview row for map/table rendering."""

    code: WilayaCode
    name_en: str
    name_fr: str
    region: str | None = None
    layer_value: float | None = None
    coverage_pct: float | None = None
    hosted_storage_mm3: float | None = None
    served_volume_mm3: float | None = None
    demand_mm3: float | None = None
    hosted_asset_count: int
    served_asset_count: int
    status_badges: list[str] = Field(default_factory=list)
    missing: bool


class OverviewResponse(BaseModel):
    """Response contract for GET /api/v1/overview."""

    layer: str
    unit: str = CANONICAL_VOLUME_UNIT
    national: NationalOverviewTotals
    status_badges: list[str] = Field(default_factory=list)
    wilayas: list[OverviewWilayaItem]
