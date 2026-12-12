"""Pydantic schemas for CSV dataset upload, staging, validation, and explicit import."""

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.core.constants import CANONICAL_VOLUME_UNIT, CsvCategory


class DatasetColumnMappingEntry(BaseModel):
    """Canonical-to-CSV-header mapping entry."""

    canonical_field: str
    source_column: str


class DatasetStagingRowItem(BaseModel):
    """Staged CSV row showing canonical conversion, original units, and validation/duplicate flags."""

    id: int
    row_number: int
    wilaya_code: str | None = None
    asset_code: str | None = None
    period_raw: str | None = None
    period_start: date | None = None
    period_end: date | None = None
    variable: str | None = None
    original_variable: str | None = None
    value_canonical: float | None = None
    unit_canonical: str = CANONICAL_VOLUME_UNIT
    original_value: float | None = None
    original_unit: str | None = None
    status: str | None = None
    source_note: str | None = None
    is_valid: bool
    validation_error: str | None = None
    is_duplicate: bool
    is_imported: bool


class DatasetUploadResponse(BaseModel):
    """Response returned by POST /api/v1/datasets/upload."""

    id: int
    filename: str
    original_filename: str
    category: CsvCategory
    sha256: str
    size_bytes: int
    encoding: str
    delimiter: str
    upload_status: str
    source_id: int
    row_count: int
    detected_headers: list[str]
    required_fields: list[str]
    optional_fields: list[str]
    suggested_mapping: dict[str, str]
    created_at: datetime


class DatasetStageRequest(BaseModel):
    """Request payload for POST /api/v1/datasets/{dataset_id}/stage."""

    column_mapping: dict[str, str] | None = Field(
        default=None,
        description="Optional canonical_field -> source_column mapping; auto-suggested if omitted",
    )


class DatasetStageResponse(BaseModel):
    """Response returned by POST /api/v1/datasets/{dataset_id}/stage."""

    id: int
    category: CsvCategory
    upload_status: str
    row_count: int
    valid_row_count: int
    error_row_count: int
    duplicate_row_count: int
    importable_row_count: int
    column_mappings: list[DatasetColumnMappingEntry]
    rows: list[DatasetStagingRowItem]


class DatasetImportRequest(BaseModel):
    """Explicit confirmation payload for POST /api/v1/datasets/{dataset_id}/import."""

    import_valid_only: bool = Field(
        default=False,
        description="If True, import valid non-duplicate rows even when other rows failed validation",
    )
    skip_duplicates: bool = Field(
        default=True,
        description="If True, skip duplicate rows without overwriting existing datasets",
    )


class DatasetImportResponse(BaseModel):
    """Response returned by POST /api/v1/datasets/{dataset_id}/import."""

    id: int
    category: CsvCategory
    upload_status: str
    source_id: int
    imported_count: int
    skipped_duplicate_count: int
    skipped_invalid_count: int
    imported_at: datetime


class DatasetSummaryItem(BaseModel):
    """Summary entry for GET /api/v1/datasets."""

    id: int
    original_filename: str
    category: CsvCategory
    upload_status: str
    row_count: int
    valid_row_count: int
    error_row_count: int
    source_id: int
    sha256: str
    created_at: datetime
    imported_at: datetime | None = None


class DatasetListResponse(BaseModel):
    """Response contract for GET /api/v1/datasets."""

    total: int
    items: list[DatasetSummaryItem]


class DatasetDetailResponse(BaseModel):
    """Response contract for GET /api/v1/datasets/{dataset_id}."""

    id: int
    filename: str
    original_filename: str
    category: CsvCategory
    upload_status: str
    encoding: str
    delimiter: str
    size_bytes: int
    sha256: str
    source_id: int
    row_count: int
    valid_row_count: int
    error_row_count: int
    duplicate_row_count: int
    created_at: datetime
    imported_at: datetime | None = None
    column_mappings: list[DatasetColumnMappingEntry]
    rows: list[DatasetStagingRowItem]
