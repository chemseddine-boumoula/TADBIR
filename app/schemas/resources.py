"""Pydantic schemas for water assets, service shares, transfers, and observations."""

from datetime import date

from pydantic import BaseModel, Field

from app.core.constants import CANONICAL_VOLUME_UNIT, DataQuality, DataStatus
from app.schemas.common import ORMBaseSchema, WilayaCode


class ReservoirSummary(ORMBaseSchema):
    """Reservoir storage parameters."""

    total_capacity_mm3: float
    dead_storage_mm3: float
    usable_capacity_mm3: float
    initial_storage_mm3: float | None = None
    evaporation_rate_monthly: float | None = None


class ServiceShareSummary(BaseModel):
    """Asset service share assigned to a wilaya."""

    wilaya_code: WilayaCode
    period_start: date
    period_end: date
    service_share: float
    status: DataStatus
    quality: DataQuality


class AssetSummary(BaseModel):
    """Unique water asset summary without double counting."""

    id: int
    code: str
    name: str
    asset_type: str
    host_wilaya_code: WilayaCode
    latitude: float | None = None
    longitude: float | None = None
    design_capacity_mm3: float | None = None
    unit: str = CANONICAL_VOLUME_UNIT
    operational_status: str
    status: DataStatus
    quality: DataQuality
    source_id: int
    latest_storage_mm3: float | None = None
    latest_production_mm3: float | None = None
    latest_release_mm3: float | None = None
    reservoir: ReservoirSummary | None = None
    service_shares: list[ServiceShareSummary] = Field(default_factory=list)


class ServedAssetSummary(BaseModel):
    """Asset serving a wilaya via an explicit service share."""

    asset_id: int
    code: str
    name: str
    asset_type: str
    host_wilaya_code: WilayaCode
    service_share: float
    served_volume_mm3: float | None = None
    unit: str = CANONICAL_VOLUME_UNIT
    status: DataStatus
    quality: DataQuality


class AssetListResponse(BaseModel):
    """Response contract for GET /api/v1/assets."""

    total: int
    wilaya: WilayaCode | None = None
    role: str | None = None
    items: list[AssetSummary]


class TransferSummary(BaseModel):
    """Inter-wilaya transfer record."""

    id: int
    code: str
    name: str
    from_wilaya_code: WilayaCode
    to_wilaya_code: WilayaCode
    period_start: date
    period_end: date
    volume_mm3: float
    unit: str = CANONICAL_VOLUME_UNIT
    loss_fraction: float
    status: DataStatus
    quality: DataQuality
    source_id: int


class ObservationItem(BaseModel):
    """Single hydrological observation preserving provenance and unit metadata."""

    id: int
    asset_id: int
    asset_code: str
    variable: str
    period_start: date
    period_end: date
    value: float
    unit: str = CANONICAL_VOLUME_UNIT
    original_value: float | None = None
    original_unit: str | None = None
    status: DataStatus
    quality: DataQuality
    source_id: int
    source_name: str
    source_note: str | None = None


class ObservationListResponse(BaseModel):
    """Response contract for GET /api/v1/observations."""

    total: int
    asset_id: int | None = None
    variable: str | None = None
    items: list[ObservationItem]
