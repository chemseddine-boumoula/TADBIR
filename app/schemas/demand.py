"""Pydantic schemas for water-demand endpoints."""

from datetime import date

from pydantic import BaseModel, Field

from app.core.constants import CANONICAL_VOLUME_UNIT, DataQuality, DataStatus
from app.schemas.common import SectorBreakdown, WilayaCode


class DemandPeriodItem(BaseModel):
    """Monthly demand observation or missing-period marker for a wilaya."""

    period: str
    period_start: date
    period_end: date
    total_mm3: float | None = None
    unit: str = CANONICAL_VOLUME_UNIT
    by_sector: SectorBreakdown | None = None
    status: DataStatus | None = None
    quality: DataQuality | None = None
    source_ids: list[int] = Field(default_factory=list)
    missing: bool = False


class DemandResponse(BaseModel):
    """Response contract for GET /api/v1/demand."""

    wilaya_code: WilayaCode
    period_from: str | None = None
    period_to: str | None = None
    unit: str = CANONICAL_VOLUME_UNIT
    total_mm3: float | None = None
    sector_totals: SectorBreakdown | None = None
    months_count: int
    missing_months_count: int
    status_badges: list[str] = Field(default_factory=list)
    items: list[DemandPeriodItem]
