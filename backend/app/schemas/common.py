"""Shared Pydantic v2 schemas, types, and API error contracts."""

from datetime import date
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.core.constants import (
    CANONICAL_VOLUME_UNIT,
    DataQuality,
    DataStatus,
    Sector,
    validate_wilaya_code,
)

WilayaCode = Annotated[str, BeforeValidator(validate_wilaya_code)]


class ORMBaseSchema(BaseModel):
    """Base schema configured for ORM attribute extraction."""

    model_config = ConfigDict(from_attributes=True)


class ErrorDetail(BaseModel):
    """Field-level validation or domain error detail."""

    field: str
    issue: str


class ErrorBody(BaseModel):
    """Standardized error envelope body."""

    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """Top-level error response wrapper."""

    error: ErrorBody


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str
    service: str
    version: str
    database: str


class MeasurementRecord(ORMBaseSchema):
    """Canonical measurement contract preserving provenance and quality."""

    value: float
    unit: str = CANONICAL_VOLUME_UNIT
    period_start: date
    period_end: date
    status: DataStatus
    source_id: int
    quality: DataQuality


class SectorBreakdown(BaseModel):
    """Monthly volume breakdown across the three canonical sectors."""

    industry: float = 0.0
    services: float = 0.0
    agriculture: float = 0.0

    def for_sector(self, sector: Sector) -> float:
        """Return volume for the specified canonical sector."""
        return float(getattr(self, sector.value))
