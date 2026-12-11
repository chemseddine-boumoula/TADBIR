"""CSV dataset upload, validation/staging, and explicit import service."""

from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import CANONICAL_VOLUME_UNIT, CsvCategory, DataQuality, DataStatus
from app.core.errors import ConflictError, DomainError, NotFoundError, ValidationError
from app.csv_import.validator import (
    OPTIONAL_FIELDS,
    REQUIRED_FIELDS_BY_CATEGORY,
    CsvPipelineValidationError,
    suggest_column_mapping,
    validate_and_parse_csv_bytes,
    validate_and_stage_rows,
    validate_column_mapping,
)
from app.persistence.models import (
    DatasetColumnMapping,
    DatasetFile,
    DatasetStagingRow,
    Observation,
    SectorDemand,
    utc_now,
)
from app.persistence.repositories import DatasetRepository, SourceRepository
from app.schemas.datasets import (
    DatasetColumnMappingEntry,
    DatasetDetailResponse,
    DatasetImportRequest,
    DatasetImportResponse,
    DatasetListResponse,
    DatasetStageRequest,
    DatasetStageResponse,
    DatasetStagingRowItem,
    DatasetSummaryItem,
    DatasetUploadResponse,
)


class CsvImportService:
    """Service orchestrating safe, staged CSV uploads and explicit domain imports."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.dataset_repo = DatasetRepository(db)
        self.source_repo = SourceRepository(db)

    def upload_csv(
        self,
        *,
        filename: str | None,
        content_type: str | None,
        raw_bytes: bytes,
        category: CsvCategory,
        source_name: str | None = None,
        delimiter: str | None = None,
    ) -> DatasetUploadResponse:
        """Validate uploaded CSV file structure, store immutable file, and create DatasetFile."""
        settings = get_settings()
        try:
            parsed = validate_and_parse_csv_bytes(
                filename=filename,
                content_type=content_type,
                raw_bytes=raw_bytes,
                max_size_bytes=settings.max_csv_size_bytes,
                explicit_delimiter=delimiter,
            )
        except CsvPipelineValidationError as exc:
            raise ValidationError(
                message="CSV upload validation failed",
                details=[{"field": exc.field, "issue": exc.issue}],
            ) from exc

        safe_orig = Path(filename or "dataset.csv").name
        stored_filename = f"{uuid4().hex}_{safe_orig}"
        upload_dir = Path(settings.csv_upload_dir)
        upload_dir.mkdir(parents=True, exist_ok=True)
        storage_path = upload_dir / stored_filename
        storage_path.write_bytes(raw_bytes)

        clean_source_name = source_name.strip() if source_name and source_name.strip() else f"CSV Upload: {safe_orig}"
        source = self.source_repo.get_or_create(
            code=f"csv_{parsed.sha256[:12]}_{uuid4().hex[:6]}",
            name=clean_source_name,
            source_type="csv_upload",
            description=f"User-uploaded CSV dataset ({category.value}): {safe_orig}",
        )

        dataset = DatasetFile(
            filename=stored_filename,
            original_filename=safe_orig,
            content_type=content_type,
            size_bytes=len(raw_bytes),
            sha256=parsed.sha256,
            category=category.value,
            encoding=parsed.encoding,
            delimiter=parsed.delimiter,
            upload_status="UPLOADED",
            row_count=len(parsed.rows),
            valid_row_count=0,
            error_row_count=0,
            storage_path=str(storage_path),
            source_id=source.id,
        )
        self.dataset_repo.add(dataset)
        self.db.commit()
        self.db.refresh(dataset)

        suggested = suggest_column_mapping(parsed.headers, category)
        return DatasetUploadResponse(
            id=dataset.id,
            filename=dataset.filename,
            original_filename=dataset.original_filename,
            category=category,
            sha256=dataset.sha256,
            size_bytes=dataset.size_bytes,
            encoding=dataset.encoding,
            delimiter=dataset.delimiter,
            upload_status=dataset.upload_status,
            source_id=dataset.source_id,
            row_count=dataset.row_count,
            detected_headers=parsed.headers,
            required_fields=list(REQUIRED_FIELDS_BY_CATEGORY[category]),
            optional_fields=list(OPTIONAL_FIELDS),
            suggested_mapping=suggested,
            created_at=dataset.created_at,
        )

    def stage_dataset(
        self,
        dataset_id: int,
        payload: DatasetStageRequest,
    ) -> DatasetStageResponse:
        """Validate column mapping, convert units to Mm3, detect duplicates, and stage rows."""
        dataset = self.dataset_repo.get_with_details(dataset_id)
        if dataset is None:
            raise NotFoundError(
                message=f"DatasetFile {dataset_id} not found",
                details=[{"field": "dataset_id", "issue": "dataset not found"}],
            )
        if dataset.upload_status == "IMPORTED":
            raise ConflictError(
                message=f"DatasetFile {dataset_id} is already imported and cannot be overwritten",
                details=[{"field": "dataset_id", "issue": "already imported"}],
            )

        storage_file = Path(dataset.storage_path)
        if not storage_file.exists():
            raise DomainError(
                message="Stored CSV file could not be found on disk",
                details=[{"field": "storage_path", "issue": "missing uploaded file"}],
            )

        settings = get_settings()
        category = CsvCategory(dataset.category)
        raw_bytes = storage_file.read_bytes()
        try:
            parsed = validate_and_parse_csv_bytes(
                filename=dataset.original_filename,
                content_type=dataset.content_type,
                raw_bytes=raw_bytes,
                max_size_bytes=settings.max_csv_size_bytes,
                explicit_delimiter=dataset.delimiter,
            )
            raw_mapping = (
                payload.column_mapping
                if payload.column_mapping is not None
                else suggest_column_mapping(parsed.headers, category)
            )
            mapping = validate_column_mapping(
                headers=parsed.headers,
                category=category,
                column_mapping=raw_mapping,
            )
        except CsvPipelineValidationError as exc:
            raise ValidationError(
                message="CSV mapping validation failed",
                details=[{"field": exc.field, "issue": exc.issue}],
            ) from exc

        known_wilayas = self.dataset_repo.get_wilaya_codes_set()
        assets_by_code = self.dataset_repo.get_assets_by_code()
        known_asset_ids = {code: asset.id for code, asset in assets_by_code.items()}
        existing_demand_keys = self.dataset_repo.existing_sector_demand_keys()
        existing_obs_keys = self.dataset_repo.existing_observation_keys()

        validated_records = validate_and_stage_rows(
            rows=parsed.rows,
            category=category,
            column_mapping=mapping,
            known_wilaya_codes=known_wilayas,
            known_asset_codes=known_asset_ids,
            existing_demand_keys=existing_demand_keys,
            existing_observation_keys=existing_obs_keys,
        )

        orm_mappings = [
            DatasetColumnMapping(
                dataset_file_id=dataset.id,
                canonical_field=canonical,
                source_column=source_col,
            )
            for canonical, source_col in mapping.items()
        ]
        orm_rows = [
            DatasetStagingRow(
                dataset_file_id=dataset.id,
                row_number=rec.row_number,
                wilaya_code=rec.wilaya_code,
                period_raw=rec.period_raw,
                period_start=rec.period_start,
                period_end=rec.period_end,
                variable=rec.variable,
                original_variable=rec.original_variable,
                value_canonical=rec.value_canonical,
                unit_canonical=rec.unit_canonical,
                original_value=rec.original_value,
                original_unit=rec.original_unit,
                asset_code=rec.asset_code,
                status=rec.status,
                source_note=rec.source_note,
                is_valid=rec.is_valid,
                validation_error=rec.validation_error,
                is_duplicate=rec.is_duplicate,
                is_imported=False,
            )
            for rec in validated_records
        ]

        self.dataset_repo.replace_mappings(dataset, orm_mappings)
        self.dataset_repo.replace_staging_rows(dataset, orm_rows)

        valid_count = sum(1 for r in validated_records if r.is_valid)
        error_count = sum(1 for r in validated_records if not r.is_valid)
        dup_count = sum(1 for r in validated_records if r.is_valid and r.is_duplicate)
        importable_count = sum(1 for r in validated_records if r.is_valid and not r.is_duplicate)

        dataset.upload_status = "STAGED"
        dataset.row_count = len(validated_records)
        dataset.valid_row_count = valid_count
        dataset.error_row_count = error_count
        self.db.commit()

        refreshed = self.dataset_repo.get_with_details(dataset.id)
        assert refreshed is not None
        ordered_rows = sorted(refreshed.staging_rows, key=lambda r: r.row_number)
        ordered_mappings = sorted(refreshed.column_mappings, key=lambda m: m.canonical_field)
        return DatasetStageResponse(
            id=refreshed.id,
            category=category,
            upload_status=refreshed.upload_status,
            row_count=refreshed.row_count,
            valid_row_count=refreshed.valid_row_count,
            error_row_count=refreshed.error_row_count,
            duplicate_row_count=dup_count,
            importable_row_count=importable_count,
            column_mappings=[
                DatasetColumnMappingEntry(
                    canonical_field=m.canonical_field,
                    source_column=m.source_column,
                )
                for m in ordered_mappings
            ],
            rows=[self._to_row_item(r) for r in ordered_rows],
        )

    def import_dataset(
        self,
        dataset_id: int,
        payload: DatasetImportRequest,
    ) -> DatasetImportResponse:
        """Explicitly confirm and import staged rows without overwriting project datasets."""
        dataset = self.dataset_repo.get_with_details(dataset_id)
        if dataset is None:
            raise NotFoundError(
                message=f"DatasetFile {dataset_id} not found",
                details=[{"field": "dataset_id", "issue": "dataset not found"}],
            )
        if dataset.upload_status == "IMPORTED":
            raise ConflictError(
                message=f"DatasetFile {dataset_id} has already been imported",
                details=[{"field": "dataset_id", "issue": "already imported"}],
            )
        if dataset.upload_status != "STAGED":
            raise DomainError(
                message=f"DatasetFile {dataset_id} must be staged before import confirmation",
                details=[{"field": "upload_status", "issue": f"current status is '{dataset.upload_status}'"}],
            )

        ordered_rows = sorted(dataset.staging_rows, key=lambda r: r.row_number)
        error_rows = [r for r in ordered_rows if not r.is_valid]
        duplicate_rows = [r for r in ordered_rows if r.is_valid and r.is_duplicate]

        if error_rows and not payload.import_valid_only:
            raise ValidationError(
                message="Dataset contains validation errors; resolve errors or set import_valid_only=true",
                details=[
                    {"field": f"row_{r.row_number}", "issue": r.validation_error or "invalid row"}
                    for r in error_rows[:25]
                ],
            )

        if duplicate_rows and not payload.skip_duplicates:
            raise ConflictError(
                message="Duplicate rows detected; existing project datasets are never overwritten",
                details=[
                    {"field": f"row_{r.row_number}", "issue": "duplicate record"}
                    for r in duplicate_rows[:25]
                ],
            )

        importable_rows = [r for r in ordered_rows if r.is_valid and not r.is_duplicate]
        if not importable_rows:
            raise DomainError(
                message="No valid non-duplicate rows available to import",
                details=[{"field": "dataset_id", "issue": "no importable rows"}],
            )

        category = CsvCategory(dataset.category)
        imported_count = 0
        runtime_skipped_dups = 0

        if category == CsvCategory.SECTOR_DEMAND:
            existing_keys = self.dataset_repo.existing_sector_demand_keys()
            for row in importable_rows:
                assert row.wilaya_code is not None
                assert row.period_start is not None
                assert row.period_end is not None
                assert row.variable is not None
                assert row.value_canonical is not None
                d_key = (row.wilaya_code, row.period_start, row.period_end, row.variable)
                if d_key in existing_keys:
                    row.is_duplicate = True
                    runtime_skipped_dups += 1
                    continue
                existing_keys.add(d_key)
                self.db.add(
                    SectorDemand(
                        wilaya_code=row.wilaya_code,
                        sector=row.variable,
                        period_start=row.period_start,
                        period_end=row.period_end,
                        value=row.value_canonical,
                        unit=CANONICAL_VOLUME_UNIT,
                        original_value=row.original_value,
                        original_unit=row.original_unit,
                        original_sector=row.original_variable,
                        status=row.status or DataStatus.OBSERVED.value,
                        quality=DataQuality.MEDIUM.value,
                        source_id=dataset.source_id,
                        dataset_file_id=dataset.id,
                        source_note=row.source_note,
                    )
                )
                row.is_imported = True
                imported_count += 1
        else:
            assets_by_code = self.dataset_repo.get_assets_by_code()
            existing_obs_keys = self.dataset_repo.existing_observation_keys()
            for row in importable_rows:
                assert row.asset_code is not None
                assert row.variable is not None
                assert row.period_start is not None
                assert row.period_end is not None
                assert row.value_canonical is not None
                asset = assets_by_code.get(row.asset_code)
                if asset is None:
                    raise DomainError(
                        message=f"Referenced asset '{row.asset_code}' no longer exists",
                        details=[{"field": f"row_{row.row_number}", "issue": "missing asset"}],
                    )
                o_key = (asset.id, row.variable, row.period_start, row.period_end)
                if o_key in existing_obs_keys:
                    row.is_duplicate = True
                    runtime_skipped_dups += 1
                    continue
                existing_obs_keys.add(o_key)
                self.db.add(
                    Observation(
                        asset_id=asset.id,
                        variable=row.variable,
                        period_start=row.period_start,
                        period_end=row.period_end,
                        value=row.value_canonical,
                        unit=CANONICAL_VOLUME_UNIT,
                        original_value=row.original_value,
                        original_unit=row.original_unit,
                        status=row.status or DataStatus.OBSERVED.value,
                        quality=DataQuality.MEDIUM.value,
                        source_id=dataset.source_id,
                        dataset_file_id=dataset.id,
                        source_note=row.source_note,
                    )
                )
                row.is_imported = True
                imported_count += 1

        if imported_count == 0:
            raise DomainError(
                message="All candidate rows conflicted with existing records; nothing imported",
                details=[{"field": "dataset_id", "issue": "all rows duplicate"}],
            )

        imported_at = utc_now()
        dataset.upload_status = "IMPORTED"
        dataset.imported_at = imported_at
        self.db.commit()

        return DatasetImportResponse(
            id=dataset.id,
            category=category,
            upload_status=dataset.upload_status,
            source_id=dataset.source_id,
            imported_count=imported_count,
            skipped_duplicate_count=len(duplicate_rows) + runtime_skipped_dups,
            skipped_invalid_count=len(error_rows),
            imported_at=imported_at,
        )

    def list_datasets(
        self,
        *,
        category: CsvCategory | None = None,
        upload_status: str | None = None,
    ) -> DatasetListResponse:
        """List uploaded datasets."""
        rows = self.dataset_repo.list_datasets(
            category=category.value if category else None,
            upload_status=upload_status,
        )
        items = [
            DatasetSummaryItem(
                id=d.id,
                original_filename=d.original_filename,
                category=CsvCategory(d.category),
                upload_status=d.upload_status,
                row_count=d.row_count,
                valid_row_count=d.valid_row_count,
                error_row_count=d.error_row_count,
                source_id=d.source_id,
                sha256=d.sha256,
                created_at=d.created_at,
                imported_at=d.imported_at,
            )
            for d in rows
        ]
        return DatasetListResponse(total=len(items), items=items)

    def get_dataset(
        self,
        dataset_id: int,
        *,
        only_errors: bool = False,
    ) -> DatasetDetailResponse:
        """Fetch dataset details, column mappings, and staged rows."""
        dataset = self.dataset_repo.get_with_details(dataset_id)
        if dataset is None:
            raise NotFoundError(
                message=f"DatasetFile {dataset_id} not found",
                details=[{"field": "dataset_id", "issue": "dataset not found"}],
            )

        ordered_rows = sorted(dataset.staging_rows, key=lambda r: r.row_number)
        dup_count = sum(1 for r in ordered_rows if r.is_valid and r.is_duplicate)
        if only_errors:
            ordered_rows = [r for r in ordered_rows if not r.is_valid]

        ordered_mappings = sorted(dataset.column_mappings, key=lambda m: m.canonical_field)
        return DatasetDetailResponse(
            id=dataset.id,
            filename=dataset.filename,
            original_filename=dataset.original_filename,
            category=CsvCategory(dataset.category),
            upload_status=dataset.upload_status,
            encoding=dataset.encoding,
            delimiter=dataset.delimiter,
            size_bytes=dataset.size_bytes,
            sha256=dataset.sha256,
            source_id=dataset.source_id,
            row_count=dataset.row_count,
            valid_row_count=dataset.valid_row_count,
            error_row_count=dataset.error_row_count,
            duplicate_row_count=dup_count,
            created_at=dataset.created_at,
            imported_at=dataset.imported_at,
            column_mappings=[
                DatasetColumnMappingEntry(
                    canonical_field=m.canonical_field,
                    source_column=m.source_column,
                )
                for m in ordered_mappings
            ],
            rows=[self._to_row_item(r) for r in ordered_rows],
        )

    @staticmethod
    def _to_row_item(row: DatasetStagingRow) -> DatasetStagingRowItem:
        return DatasetStagingRowItem(
            id=row.id,
            row_number=row.row_number,
            wilaya_code=row.wilaya_code,
            asset_code=row.asset_code,
            period_raw=row.period_raw,
            period_start=row.period_start,
            period_end=row.period_end,
            variable=row.variable,
            original_variable=row.original_variable,
            value_canonical=row.value_canonical,
            unit_canonical=row.unit_canonical,
            original_value=row.original_value,
            original_unit=row.original_unit,
            status=row.status,
            source_note=row.source_note,
            is_valid=row.is_valid,
            validation_error=row.validation_error,
            is_duplicate=row.is_duplicate,
            is_imported=row.is_imported,
        )
