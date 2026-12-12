"""Pydantic schemas for AI model metadata and baseline prediction outputs."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.constants import CANONICAL_VOLUME_UNIT, DataQuality, DataStatus
from app.schemas.common import WilayaCode

SUPPORTED_AI_TARGETS: tuple[str, ...] = (
    "demand",
    "inflow",
    "storage",
    "release",
    "production",
)


ALL_AI_TARGETS: tuple[str, ...] = (*SUPPORTED_AI_TARGETS, "wai", "crisis_probability")


class ModelCard(BaseModel):
    """Metadata describing the active AI adapter and its operational boundaries."""

    model_name: str
    model_version: str
    adapter_type: str
    available: bool
    status: Literal["ready", "unavailable"]
    description: str
    supported_targets: list[str]
    unit: str = CANONICAL_VOLUME_UNIT
    min_samples_required: int = 3
    scope_note: str


class ModelPredictRequest(BaseModel):
    """Request payload for POST /api/v1/ai/predict."""

    wilaya_code: WilayaCode
    target_variable: str = Field(
        description="Target variable: demand, inflow, storage, release, or production"
    )
    period: str = Field(description="Target forecast month YYYY-MM")
    dataset_file_id: int | None = None

    @field_validator("target_variable")
    @classmethod
    def _validate_target(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in ALL_AI_TARGETS:
            raise ValueError(
                f"Unsupported target_variable '{value}'; allowed: {', '.join(ALL_AI_TARGETS)}"
            )
        return cleaned


class ModelPrediction(BaseModel):
    """Response contract for POST /api/v1/ai/predict and ModelAdapter.predict()."""

    inference_id: int | None = None
    model_name: str
    model_version: str
    adapter_available: bool
    sufficient_data: bool
    prediction_status: Literal["ok", "insufficient_data", "adapter_unavailable"]
    wilaya_code: WilayaCode
    target_variable: str
    period: str
    period_start: date
    period_end: date
    predicted_value: float | None = None
    lower_bound: float | None = None
    upper_bound: float | None = None
    unit: str = CANONICAL_VOLUME_UNIT
    status: DataStatus = DataStatus.FORECAST
    quality: DataQuality = DataQuality.UNKNOWN
    sample_count: int = 0
    percentile_basis: str | None = None
    message: str | None = None
    created_at: datetime | None = None
