"""Pure CSV file, mapping, and row-level validation with unit conversion and duplicate detection."""

import csv
import hashlib
import io
import math
from dataclasses import dataclass
from datetime import date

from app.core.constants import (
    CANONICAL_VOLUME_UNIT,
    VOLUME_TO_MM3_FACTOR,
    CsvCategory,
    DataStatus,
    validate_wilaya_code,
)
from app.core.periods import parse_year_month
from app.demand.domain import normalize_sector_name

ALLOWED_CSV_CONTENT_TYPES: frozenset[str] = frozenset(
    {
        "text/csv",
        "application/csv",
        "application/vnd.ms-excel",
        "text/plain",
        "application/octet-stream",
    }
)

ALLOWED_DELIMITERS: tuple[str, ...] = (",", ";", "\t")

REQUIRED_FIELDS_BY_CATEGORY: dict[CsvCategory, tuple[str, ...]] = {
    CsvCategory.SECTOR_DEMAND: ("wilaya_code", "period", "sector", "value", "unit"),
    CsvCategory.RESERVOIR_OBSERVATION: ("asset_code", "period", "variable", "value", "unit"),
}

OPTIONAL_FIELDS: tuple[str, ...] = ("status", "source_note")

ALLOWED_OBSERVATION_VARIABLES: frozenset[str] = frozenset(
    {"storage", "inflow", "release", "production", "evaporation", "spill"}
)

UNIT_CASE_MAP: dict[str, str] = {
    "mm3": "Mm3",
    "hm3": "hm3",
    "m3": "m3",
}

_FIELD_SYNONYMS: dict[str, tuple[str, ...]] = {
    "wilaya_code": ("wilaya_code", "wilaya", "code_wilaya", "wilaya_id"),
    "asset_code": ("asset_code", "asset", "reservoir_code", "dam_code", "code"),
    "period": ("period", "month", "date", "year_month", "period_month"),
    "sector": ("sector", "demand_sector", "usage_sector"),
    "variable": ("variable", "metric", "parameter", "observation_type"),
    "value": ("value", "volume", "amount", "quantity", "val"),
    "unit": ("unit", "units", "uom"),
    "status": ("status", "data_status", "provenance_status"),
    "source_note": ("source_note", "note", "notes", "comment"),
}


class CsvPipelineValidationError(ValueError):
    """Raised when file-level, structural, or mapping validation fails in strict order."""

    def __init__(self, field: str, issue: str) -> None:
        super().__init__(issue)
        self.field = field
        self.issue = issue


@dataclass(frozen=True, slots=True)
class ParsedCsvDocument:
    """Validated CSV file structure and parsed row dictionaries."""

    sha256: str
    encoding: str
    delimiter: str
    headers: list[str]
    rows: list[dict[str, str]]


@dataclass(frozen=True, slots=True)
class ValidatedStagingRecord:
    """Validated/staged row ready for DatasetStagingRow persistence."""

    row_number: int
    wilaya_code: str | None
    period_raw: str | None
    period_start: date | None
    period_end: date | None
    variable: str | None
    original_variable: str | None
    value_canonical: float | None
    unit_canonical: str
    original_value: float | None
    original_unit: str | None
    asset_code: str | None
    status: str | None
    source_note: str | None
    is_valid: bool
    validation_error: str | None
    is_duplicate: bool


def detect_delimiter(text: str, explicit_delimiter: str | None = None) -> str:
    """Validate an explicit delimiter or deterministically detect one from the header line."""
    if explicit_delimiter is not None:
        if explicit_delimiter not in ALLOWED_DELIMITERS:
            raise CsvPipelineValidationError(
                "delimiter",
                f"Unsupported delimiter '{explicit_delimiter}'; expected one of ',', ';', or '\\t'",
            )
        return explicit_delimiter

    first_line = text.splitlines()[0] if text.splitlines() else ""
    counts = {delim: first_line.count(delim) for delim in ALLOWED_DELIMITERS}
    best_delim = max(ALLOWED_DELIMITERS, key=lambda d: counts[d])
    return best_delim if counts[best_delim] > 0 else ","


def validate_and_parse_csv_bytes(
    *,
    filename: str | None,
    content_type: str | None,
    raw_bytes: bytes,
    max_size_bytes: int,
    explicit_delimiter: str | None = None,
) -> ParsedCsvDocument:
    """Validate uploaded CSV bytes in strict spec order:
    1. File extension (.csv)
    2. Content type (if supplied)
    3. Non-empty & max size limit
    4. UTF-8 decoding
    5. Delimiter & structural CSV parsing (headers, duplicate headers, row widths, >=1 data row)
    """
    clean_name = (filename or "").strip()
    if not clean_name.lower().endswith(".csv"):
        raise CsvPipelineValidationError("file", "Uploaded file must have a .csv extension")

    if content_type:
        base_ct = content_type.split(";")[0].strip().lower()
        if base_ct and base_ct not in ALLOWED_CSV_CONTENT_TYPES:
            raise CsvPipelineValidationError(
                "file",
                f"Unsupported content type '{base_ct}' for CSV upload",
            )

    if len(raw_bytes) == 0:
        raise CsvPipelineValidationError("file", "Uploaded CSV file is empty")

    if len(raw_bytes) > max_size_bytes:
        raise CsvPipelineValidationError(
            "file",
            f"Uploaded CSV exceeds maximum allowed size of {max_size_bytes} bytes",
        )

    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CsvPipelineValidationError(
            "file",
            "CSV file must be valid UTF-8 encoded text",
        ) from exc

    if not decoded.strip():
        raise CsvPipelineValidationError("file", "Uploaded CSV file contains no content")

    delimiter = detect_delimiter(decoded, explicit_delimiter)
    reader = csv.reader(io.StringIO(decoded), delimiter=delimiter)
    try:
        all_rows = list(reader)
    except csv.Error as exc:
        raise CsvPipelineValidationError("file", f"Malformed CSV syntax: {exc}") from exc

    if not all_rows:
        raise CsvPipelineValidationError("file", "CSV file is missing a header row")

    raw_headers = all_rows[0]
    headers = [h.strip() for h in raw_headers]
    if not headers or any(not h for h in headers):
        raise CsvPipelineValidationError("file", "CSV header contains empty column names")

    if len(set(headers)) != len(headers):
        raise CsvPipelineValidationError("file", "CSV header contains duplicate column names")

    data_rows: list[dict[str, str]] = []
    for idx, row_values in enumerate(all_rows[1:], start=2):
        # Skip completely blank trailing lines
        if not row_values or all(cell.strip() == "" for cell in row_values):
            continue
        if len(row_values) != len(headers):
            raise CsvPipelineValidationError(
                "file",
                f"Line {idx} has {len(row_values)} column(s), expected {len(headers)}",
            )
        data_rows.append(dict(zip(headers, row_values, strict=True)))

    if not data_rows:
        raise CsvPipelineValidationError("file", "CSV file contains headers but no data rows")

    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    return ParsedCsvDocument(
        sha256=sha256,
        encoding="utf-8",
        delimiter=delimiter,
        headers=headers,
        rows=data_rows,
    )


def suggest_column_mapping(headers: list[str], category: CsvCategory) -> dict[str, str]:
    """Auto-suggest canonical_field -> source_column mapping from CSV headers."""
    header_lookup = {h.strip().lower(): h for h in headers}
    allowed_fields = REQUIRED_FIELDS_BY_CATEGORY[category] + OPTIONAL_FIELDS
    suggested: dict[str, str] = {}
    used_headers: set[str] = set()

    for canonical in allowed_fields:
        for synonym in _FIELD_SYNONYMS.get(canonical, (canonical,)):
            matched = header_lookup.get(synonym)
            if matched and matched not in used_headers:
                suggested[canonical] = matched
                used_headers.add(matched)
                break
    return suggested


def validate_column_mapping(
    *,
    headers: list[str],
    category: CsvCategory,
    column_mapping: dict[str, str],
) -> dict[str, str]:
    """Validate mapping completeness, valid source columns, and bijection."""
    required = REQUIRED_FIELDS_BY_CATEGORY[category]
    allowed = set(required) | set(OPTIONAL_FIELDS)
    header_set = set(headers)

    for canonical in column_mapping:
        if canonical not in allowed:
            raise CsvPipelineValidationError(
                "column_mapping",
                f"Unsupported canonical field '{canonical}' for category '{category.value}'",
            )

    cleaned: dict[str, str] = {}
    used_sources: set[str] = set()
    for canonical, source_col in column_mapping.items():
        src = source_col.strip()
        if src not in header_set:
            raise CsvPipelineValidationError(
                "column_mapping",
                f"Mapped source column '{src}' for '{canonical}' does not exist in CSV headers",
            )
        if src in used_sources:
            raise CsvPipelineValidationError(
                "column_mapping",
                f"Source column '{src}' cannot be mapped to multiple canonical fields",
            )
        cleaned[canonical] = src
        used_sources.add(src)

    missing_required = [field for field in required if field not in cleaned]
    if missing_required:
        raise CsvPipelineValidationError(
            "column_mapping",
            f"Missing required column mapping(s): {', '.join(missing_required)}",
        )

    return cleaned


def convert_volume_to_mm3(original_value: float, raw_unit: str) -> tuple[float, str, str]:
    """Validate unit (Mm3, m3, hm3) and convert to canonical Mm3."""
    trimmed = raw_unit.strip()
    canonical_unit = UNIT_CASE_MAP.get(trimmed.lower())
    if canonical_unit is None:
        raise ValueError(f"Unsupported unit '{raw_unit}'; allowed: Mm3, m3, hm3")
    factor = VOLUME_TO_MM3_FACTOR[canonical_unit]
    return round(original_value * factor, 9), canonical_unit, trimmed


def validate_and_stage_rows(
    *,
    rows: list[dict[str, str]],
    category: CsvCategory,
    column_mapping: dict[str, str],
    known_wilaya_codes: set[str],
    known_asset_codes: dict[str, int],
    existing_demand_keys: set[tuple[str, date, date, str]],
    existing_observation_keys: set[tuple[int, str, date, date]],
) -> list[ValidatedStagingRecord]:
    """Validate rows in strict spec order and flag intra-file & database duplicates."""
    required = REQUIRED_FIELDS_BY_CATEGORY[category]
    staged: list[ValidatedStagingRecord] = []

    seen_demand_keys: set[tuple[str, date, date, str]] = set()
    seen_obs_keys: set[tuple[int, str, date, date]] = set()

    for idx, row in enumerate(rows, start=1):
        def _get(field: str) -> str:
            col = column_mapping.get(field)
            return row.get(col, "").strip() if col else ""

        raw_period = _get("period")
        raw_value = _get("value")
        raw_unit = _get("unit")
        raw_status = _get("status")
        raw_note = _get("source_note") or None
        raw_wilaya = _get("wilaya_code") if category == CsvCategory.SECTOR_DEMAND else ""
        raw_sector = _get("sector") if category == CsvCategory.SECTOR_DEMAND else ""
        raw_asset = _get("asset_code") if category == CsvCategory.RESERVOIR_OBSERVATION else ""
        raw_var = _get("variable") if category == CsvCategory.RESERVOIR_OBSERVATION else ""

        def _error_record(err_msg: str) -> ValidatedStagingRecord:
            return ValidatedStagingRecord(
                row_number=idx,
                wilaya_code=raw_wilaya or None,
                period_raw=raw_period or None,
                period_start=None,
                period_end=None,
                variable=(raw_sector or raw_var or None),
                original_variable=(raw_sector or raw_var or None),
                value_canonical=None,
                unit_canonical=CANONICAL_VOLUME_UNIT,
                original_value=None,
                original_unit=raw_unit or None,
                asset_code=raw_asset or None,
                status=raw_status or None,
                source_note=raw_note,
                is_valid=False,
                validation_error=err_msg,
                is_duplicate=False,
            )

        # 1. Required fields non-blank in strict order
        missing_fields = [f for f in required if not _get(f)]
        if missing_fields:
            staged.append(_error_record(f"Missing required value(s): {', '.join(missing_fields)}"))
            continue

        # 2. Entity reference check (wilaya_code or asset_code)
        wilaya_code: str | None = None
        asset_code: str | None = None
        asset_id: int | None = None
        if category == CsvCategory.SECTOR_DEMAND:
            try:
                wilaya_code = validate_wilaya_code(raw_wilaya)
            except ValueError as exc:
                staged.append(_error_record(f"Invalid wilaya_code '{raw_wilaya}': {exc}"))
                continue
            if wilaya_code not in known_wilaya_codes:
                staged.append(_error_record(f"Unknown wilaya_code '{wilaya_code}' not loaded in database"))
                continue
        else:
            asset_code = raw_asset
            asset_id = known_asset_codes.get(asset_code)
            if asset_id is None:
                staged.append(_error_record(f"Unknown asset_code '{asset_code}'"))
                continue

        # 3. Period format check (YYYY-MM)
        try:
            period_start, period_end = parse_year_month(raw_period)
        except ValueError as exc:
            staged.append(_error_record(f"Invalid period '{raw_period}': {exc}"))
            continue

        # 4. Category classifier check (sector or variable)
        if category == CsvCategory.SECTOR_DEMAND:
            try:
                canonical_sector = normalize_sector_name(raw_sector)
            except ValueError as exc:
                staged.append(_error_record(str(exc)))
                continue
            canonical_var = canonical_sector.value
            original_var = raw_sector
        else:
            norm_var = raw_var.lower()
            if norm_var not in ALLOWED_OBSERVATION_VARIABLES:
                allowed_list = ", ".join(sorted(ALLOWED_OBSERVATION_VARIABLES))
                staged.append(
                    _error_record(f"Unsupported observation variable '{raw_var}'; allowed: {allowed_list}")
                )
                continue
            canonical_var = norm_var
            original_var = raw_var

        # 5. Numeric value & non-negativity check
        try:
            original_value = float(raw_value)
        except ValueError:
            staged.append(_error_record(f"Invalid numeric value '{raw_value}'"))
            continue
        if not math.isfinite(original_value) or original_value < 0.0:
            staged.append(_error_record(f"Value '{raw_value}' must be finite and non-negative"))
            continue

        # 6. Unit validation & canonical Mm3 conversion
        try:
            value_canonical, _matched_unit, original_unit = convert_volume_to_mm3(original_value, raw_unit)
        except ValueError as exc:
            staged.append(_error_record(str(exc)))
            continue

        # 7. Optional provenance status check
        if raw_status:
            try:
                resolved_status = DataStatus(raw_status.upper()).value
            except ValueError:
                allowed_st = ", ".join(s.value for s in DataStatus)
                staged.append(_error_record(f"Unsupported status '{raw_status}'; allowed: {allowed_st}"))
                continue
        else:
            resolved_status = DataStatus.OBSERVED.value

        # 8. Duplicate detection (intra-file or existing DB dataset)
        is_duplicate = False
        if category == CsvCategory.SECTOR_DEMAND:
            assert wilaya_code is not None
            d_key = (wilaya_code, period_start, period_end, canonical_var)
            if d_key in seen_demand_keys or d_key in existing_demand_keys:
                is_duplicate = True
            else:
                seen_demand_keys.add(d_key)
        else:
            assert asset_id is not None
            o_key = (asset_id, canonical_var, period_start, period_end)
            if o_key in seen_obs_keys or o_key in existing_observation_keys:
                is_duplicate = True
            else:
                seen_obs_keys.add(o_key)

        staged.append(
            ValidatedStagingRecord(
                row_number=idx,
                wilaya_code=wilaya_code,
                period_raw=raw_period,
                period_start=period_start,
                period_end=period_end,
                variable=canonical_var,
                original_variable=original_var,
                value_canonical=value_canonical,
                unit_canonical=CANONICAL_VOLUME_UNIT,
                original_value=original_value,
                original_unit=original_unit,
                asset_code=asset_code,
                status=resolved_status,
                source_note=raw_note,
                is_valid=True,
                validation_error=None,
                is_duplicate=is_duplicate,
            )
        )

    return staged
