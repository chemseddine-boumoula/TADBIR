"""Pydantic schemas for wilaya listings and detailed profiles."""

from datetime import date

from pydantic import BaseModel, Field

from app.core.constants import CANONICAL_VOLUME_UNIT, DataQuality, DataStatus
from app.schemas.common import SectorBreakdown, WilayaCode
from app.schemas.resources import AssetSummary, ServedAssetSummary, TransferSummary


class WilayaResourceMetrics(BaseModel):
    """Separated hosted capacity/storage, served volume, and transfers for a wilaya."""

    hosted_asset_count: int
    served_asset_count: int
    hosted_capacity_mm3: float | None = None
    hosted_storage_mm3: float | None = None
    served_volume_mm3: float | None = None
    transfer_in_mm3: float
    transfer_out_mm3: float
    net_transfer_mm3: float
    effective_available_supply_mm3: float | None = None
    unit: str = CANONICAL_VOLUME_UNIT


class WilayaLatestDemand(BaseModel):
    """Latest monthly demand breakdown for a wilaya."""

    period_start: date
    period_end: date
    total_mm3: float
    unit: str = CANONICAL_VOLUME_UNIT
    by_sector: SectorBreakdown
    status: DataStatus
    quality: DataQuality


class WilayaSummary(BaseModel):
    """Summary entry for GET /api/v1/wilayas."""

    code: WilayaCode
    name_en: str
    name_fr: str
    region: str | None = None
    hosted_asset_count: int
    served_asset_count: int
    hosted_capacity_mm3: float | None = None
    hosted_storage_mm3: float | None = None
    served_volume_mm3: float | None = None
    latest_demand_mm3: float | None = None
    coverage_pct: float | None = None
    status_badges: list[str] = Field(default_factory=list)
    data_available: bool


class WilayaListResponse(BaseModel):
    """Response contract for GET /api/v1/wilayas."""

    total: int
    items: list[WilayaSummary]


class WilayaProfileResponse(BaseModel):
    """Detailed wilaya profile for GET /api/v1/wilayas/{code}."""

    code: WilayaCode
    name_en: str
    name_fr: str
    name_ar: str | None = None
    region: str | None = None
    area_km2: float | None = None
    population: int | None = None
    centroid_lat: float | None = None
    centroid_lon: float | None = None
    geometry_status: str
    resources: WilayaResourceMetrics
    latest_demand: WilayaLatestDemand | None = None
    coverage_pct: float | None = None
    hosted_assets: list[AssetSummary] = Field(default_factory=list)
    served_assets: list[ServedAssetSummary] = Field(default_factory=list)
    transfers: list[TransferSummary] = Field(default_factory=list)
    status_badges: list[str] = Field(default_factory=list)
