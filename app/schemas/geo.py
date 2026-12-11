"""Pydantic schemas for GeoJSON wilaya endpoints."""

from typing import Any

from pydantic import BaseModel


class GeoFeature(BaseModel):
    """GeoJSON Feature representation."""

    type: str = "Feature"
    id: str
    geometry: dict[str, Any]
    properties: dict[str, Any]


class GeoWilayasResponse(BaseModel):
    """GeoJSON FeatureCollection for GET /api/v1/geo/wilayas."""

    type: str = "FeatureCollection"
    layer: str
    is_placeholder: bool
    placeholder_note: str | None = None
    features: list[GeoFeature]
