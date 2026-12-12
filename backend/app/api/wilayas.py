"""Wilaya API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.geo.service import GeoService
from app.persistence.session import get_db
from app.schemas.wilaya import WilayaListResponse, WilayaProfileResponse

router = APIRouter(prefix="/wilayas", tags=["wilayas"])


@router.get("", response_model=WilayaListResponse, summary="List All 69 Wilayas")
def list_wilayas(db: Session = Depends(get_db)) -> WilayaListResponse:
    """Return summary metrics for all 69 wilayas."""
    return GeoService(db).list_wilayas()


@router.get("/{code}", response_model=WilayaProfileResponse, summary="Get Wilaya Profile")
def get_wilaya(code: str, db: Session = Depends(get_db)) -> WilayaProfileResponse:
    """Return detailed profile and water-resource breakdown for one wilaya ('01'-'69')."""
    return GeoService(db).get_wilaya_profile(code)
