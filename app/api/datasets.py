"""CSV dataset upload, validation/staging, and explicit import API routes."""

from fastapi import APIRouter, Body, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.constants import CsvCategory
from app.csv_import.service import CsvImportService
from app.persistence.session import get_db
from app.schemas.datasets import (
    DatasetDetailResponse,
    DatasetImportRequest,
    DatasetImportResponse,
    DatasetListResponse,
    DatasetStageRequest,
    DatasetStageResponse,
    DatasetUploadResponse,
)

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.post(
    "/upload",
    response_model=DatasetUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload CSV Dataset",
)
async def upload_dataset(
    file: UploadFile = File(...),
    category: CsvCategory = Form(...),
    source_name: str | None = Form(default=None),
    delimiter: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> DatasetUploadResponse:
    """Validate file & CSV structure, store immutable upload, and return mapping suggestions."""
    raw_bytes = await file.read()
    return CsvImportService(db).upload_csv(
        filename=file.filename,
        content_type=file.content_type,
        raw_bytes=raw_bytes,
        category=category,
        source_name=source_name,
        delimiter=delimiter,
    )


@router.post(
    "/{dataset_id}/stage",
    response_model=DatasetStageResponse,
    summary="Validate and Stage CSV Rows",
)
def stage_dataset(
    dataset_id: int,
    payload: DatasetStageRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> DatasetStageResponse:
    """Apply column mapping, validate rows in strict order, convert units to Mm3, and stage rows."""
    return CsvImportService(db).stage_dataset(
        dataset_id=dataset_id,
        payload=payload or DatasetStageRequest(),
    )


@router.post(
    "/{dataset_id}/import",
    response_model=DatasetImportResponse,
    summary="Confirm Explicit CSV Import",
)
def import_dataset(
    dataset_id: int,
    payload: DatasetImportRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> DatasetImportResponse:
    """Explicitly confirm import of staged rows into domain tables without overwriting existing data."""
    return CsvImportService(db).import_dataset(
        dataset_id=dataset_id,
        payload=payload or DatasetImportRequest(),
    )


@router.get(
    "",
    response_model=DatasetListResponse,
    summary="List Uploaded CSV Datasets",
)
def list_datasets(
    category: CsvCategory | None = Query(default=None),
    upload_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> DatasetListResponse:
    """List uploaded CSV datasets and their staging/import status."""
    return CsvImportService(db).list_datasets(
        category=category,
        upload_status=upload_status,
    )


@router.get(
    "/{dataset_id}",
    response_model=DatasetDetailResponse,
    summary="Get CSV Dataset Details and Staged Rows",
)
def get_dataset(
    dataset_id: int,
    only_errors: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> DatasetDetailResponse:
    """Retrieve dataset metadata, column mappings, and staged rows."""
    return CsvImportService(db).get_dataset(dataset_id, only_errors=only_errors)
