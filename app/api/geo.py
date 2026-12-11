"""Geography GeoJSON API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.geo.service import GeoService
from app.persistence.session import get_db
from app.schemas.geo import GeoWilayasResponse

router = APIRouter(prefix="/geo", tags=["geo"])


@router.get("/wilayas", response_model=GeoWilayasResponse, summary="Get Wilayas GeoJSON")
def get_wilayas_geo(
    layer: str = Query(default="coverage", description="Metric layer embedded in feature properties"),
    db: Session = Depends(get_db),
) -> GeoWilayasResponse:
    """Return GeoJSON FeatureCollection for all 69 wilayas."""
    return GeoService(db).get_wilayas_geojson(layer=layer)
