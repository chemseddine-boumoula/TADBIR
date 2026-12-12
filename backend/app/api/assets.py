"""Water-asset API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.persistence.session import get_db
from app.resources.service import ResourceService
from app.schemas.resources import AssetListResponse

router = APIRouter(prefix="/assets", tags=["assets"])


@router.get("", response_model=AssetListResponse, summary="List Water Assets")
def list_assets(
    wilaya: str | None = Query(default=None, description="Wilaya code ('01'-'69')"),
    role: str | None = Query(default=None, description="Filter role: hosted or serves"),
    db: Session = Depends(get_db),
) -> AssetListResponse:
    """List water assets optionally filtered by wilaya and role ('hosted' or 'serves')."""
    return ResourceService(db).list_assets(wilaya=wilaya, role=role)
