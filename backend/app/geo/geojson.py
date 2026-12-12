"""Pure GeoJSON assembly for Algeria's 69 wilayas.

If an official boundary dataset is not provided at data/wilayas.geojson, this
module builds a documented placeholder FeatureCollection using administrative
centroid points so frontend map layers remain interoperable without inventing
boundary polygons.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class WilayaGeoInput:
    """Pure data transfer record for building a wilaya GeoJSON feature."""

    code: str
    name_en: str
    name_fr: str
    region: str | None
    centroid_lat: float | None
    centroid_lon: float | None
    geometry_status: str
    metrics: dict[str, Any]


def load_boundary_geometries(geojson_path: Path) -> dict[str, dict[str, Any]]:
    """Load optional boundary geometries keyed by wilaya code from disk."""
    if not geojson_path.is_file():
        return {}
    raw = json.loads(geojson_path.read_text(encoding="utf-8"))
    geometries: dict[str, dict[str, Any]] = {}
    for feature in raw.get("features", []):
        props = feature.get("properties") or {}
        code = props.get("code") or props.get("wilaya_code")
        geom = feature.get("geometry")
        if isinstance(code, str) and isinstance(geom, dict):
            geometries[code] = geom
    return geometries


def build_wilayas_feature_collection(
    items: list[WilayaGeoInput],
    geojson_path: Path | None = None,
) -> dict[str, Any]:
    """Assemble a GeoJSON FeatureCollection for all wilayas."""
    external_geoms = load_boundary_geometries(geojson_path) if geojson_path else {}
    features: list[dict[str, Any]] = []
    uses_placeholder = False

    for item in items:
        geom = external_geoms.get(item.code)
        if geom is None:
            uses_placeholder = True
            lon = item.centroid_lon if item.centroid_lon is not None else 3.0
            lat = item.centroid_lat if item.centroid_lat is not None else 28.0
            geom = {
                "type": "Point",
                "coordinates": [lon, lat],
            }
            geom_status = "placeholder"
        else:
            geom_status = "official"

        properties: dict[str, Any] = {
            "code": item.code,
            "name_en": item.name_en,
            "name_fr": item.name_fr,
            "region": item.region,
            "geometry_status": geom_status,
            **item.metrics,
        }
        features.append(
            {
                "type": "Feature",
                "id": item.code,
                "geometry": geom,
                "properties": properties,
            }
        )

    return {
        "type": "FeatureCollection",
        "is_placeholder": uses_placeholder,
        "placeholder_note": (
            "Placeholder centroid Point geometries used because data/wilayas.geojson is not present."
            if uses_placeholder
            else None
        ),
        "features": features,
    }
