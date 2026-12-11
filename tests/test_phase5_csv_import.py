"""Phase 5 tests: strict CSV upload validation order, staging, unit conversion, duplicates, and import."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import CsvCategory, DataStatus
from app.csv_import.validator import (
    CsvPipelineValidationError,
    convert_volume_to_mm3,
    validate_and_parse_csv_bytes,
    validate_and_stage_rows,
    validate_column_mapping,
)
from app.persistence.models import Observation, SectorDemand


@pytest.fixture()
def isolated_upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    upload_dir = tmp_path / "csv_uploads"
    monkeypatch.setattr(get_settings(), "csv_upload_dir", str(upload_dir))
    return upload_dir


def test_csv_file_and_mapping_validation_order() -> None:
    # 1. Extension check before content/size
    with pytest.raises(CsvPipelineValidationError, match=r"\.csv extension"):
        validate_and_parse_csv_bytes(
            filename="data.txt",
            content_type="text/plain",
            raw_bytes=b"",
            max_size_bytes=1024,
        )

    # 2. Content-type check
    with pytest.raises(CsvPipelineValidationError, match="Unsupported content type"):
        validate_and_parse_csv_bytes(
            filename="data.csv",
            content_type="application/pdf",
            raw_bytes=b"a,b\n1,2\n",
            max_size_bytes=1024,
        )

    # 3. Empty file check
    with pytest.raises(CsvPipelineValidationError, match="empty"):
        validate_and_parse_csv_bytes(
            filename="data.csv",
            content_type="text/csv",
            raw_bytes=b"",
            max_size_bytes=1024,
        )

    # 4. Max size check
    with pytest.raises(CsvPipelineValidationError, match="maximum allowed size"):
        validate_and_parse_csv_bytes(
            filename="data.csv",
            content_type="text/csv",
            raw_bytes=b"a,b\n1,2\n",
            max_size_bytes=5,
        )

    # 5. UTF-8 decoding check
    with pytest.raises(CsvPipelineValidationError, match="UTF-8"):
        validate_and_parse_csv_bytes(
            filename="data.csv",
            content_type="text/csv",
            raw_bytes=b"\xff\xfe\x00\x00",
            max_size_bytes=1024,
        )

    # 6. Structural checks: duplicate header, header-only, mismatched column count
    with pytest.raises(CsvPipelineValidationError, match="duplicate column names"):
        validate_and_parse_csv_bytes(
            filename="data.csv",
            content_type="text/csv",
            raw_bytes=b"wilaya,wilaya\n16,16\n",
            max_size_bytes=1024,
        )

    with pytest.raises(CsvPipelineValidationError, match="no data rows"):
        validate_and_parse_csv_bytes(
            filename="data.csv",
            content_type="text/csv",
            raw_bytes=b"wilaya_code,period,sector,value,unit\n",
            max_size_bytes=1024,
        )

    with pytest.raises(CsvPipelineValidationError, match="Line 2 has 2 column"):
        validate_and_parse_csv_bytes(
            filename="data.csv",
            content_type="text/csv",
            raw_bytes=b"wilaya_code,period,sector\n16,2024-01\n",
            max_size_bytes=1024,
        )

    # 7. Column mapping validation
    with pytest.raises(CsvPipelineValidationError, match="Missing required column mapping"):
        validate_column_mapping(
            headers=["w", "p", "s", "v"],
            category=CsvCategory.SECTOR_DEMAND,
            column_mapping={"wilaya_code": "w", "period": "p", "sector": "s", "value": "v"},
        )

    with pytest.raises(CsvPipelineValidationError, match="cannot be mapped to multiple"):
        validate_column_mapping(
            headers=["w", "p", "s", "v"],
            category=CsvCategory.SECTOR_DEMAND,
            column_mapping={
                "wilaya_code": "w",
                "period": "p",
                "sector": "s",
                "value": "v",
                "unit": "v",
            },
        )


def test_csv_row_validation_order_and_unit_conversion() -> None:
    # Unit conversions Mm3, m3, hm3 -> Mm3
    assert convert_volume_to_mm3(2.5, "Mm3") == (2.5, "Mm3", "Mm3")
    assert convert_volume_to_mm3(1_500_000.0, "m3") == (1.5, "m3", "m3")
    assert convert_volume_to_mm3(4.2, "hm3") == (4.2, "hm3", "hm3")
    with pytest.raises(ValueError, match="Unsupported unit"):
        convert_volume_to_mm3(1.0, "gallons")

    # Multi-error rows verify exact strict validation order:
    # 1) missing required -> 2) entity -> 3) period -> 4) sector/var -> 5) numeric -> 6) unit -> 7) status
    mapping = {
        "wilaya_code": "wilaya_code",
        "period": "period",
        "sector": "sector",
        "value": "value",
        "unit": "unit",
        "status": "status",
    }
    rows = [
        # Row 1: missing unit AND bad wilaya -> fails on missing required value first
        {"wilaya_code": "99", "period": "bad", "sector": "bad", "value": "-1", "unit": "", "status": "BAD"},
        # Row 2: invalid wilaya AND bad period -> fails on wilaya_code first
        {"wilaya_code": "99", "period": "bad", "sector": "bad", "value": "-1", "unit": "gal", "status": "BAD"},
        # Row 3: valid wilaya, bad period AND bad sector -> fails on period first
        {"wilaya_code": "16", "period": "2024-13", "sector": "bad", "value": "-1", "unit": "gal", "status": "BAD"},
        # Row 4: valid wilaya & period, bad sector AND negative value -> fails on sector first
        {"wilaya_code": "16", "period": "2025-01", "sector": "mining", "value": "-1", "unit": "gal", "status": "BAD"},
        # Row 5: negative value AND bad unit -> fails on numeric value first
        {"wilaya_code": "16", "period": "2025-01", "sector": "services", "value": "-2.0", "unit": "gal", "status": "BAD"},
        # Row 6: bad unit AND bad status -> fails on unit first
        {"wilaya_code": "16", "period": "2025-01", "sector": "services", "value": "2.0", "unit": "liters", "status": "BAD"},
        # Row 7: bad status -> fails on status
        {"wilaya_code": "16", "period": "2025-01", "sector": "services", "value": "2.0", "unit": "m3", "status": "FAKE"},
    ]
    staged = validate_and_stage_rows(
        rows=rows,
        category=CsvCategory.SECTOR_DEMAND,
        column_mapping=mapping,
        known_wilaya_codes={"16"},
        known_asset_codes={},
        existing_demand_keys=set(),
        existing_observation_keys=set(),
    )
    assert all(not r.is_valid for r in staged)
    assert "Missing required value" in (staged[0].validation_error or "")
    assert "Invalid wilaya_code" in (staged[1].validation_error or "")
    assert "Invalid period" in (staged[2].validation_error or "")
    assert "Unsupported sector" in (staged[3].validation_error or "")
    assert "non-negative" in (staged[4].validation_error or "")
    assert "Unsupported unit" in (staged[5].validation_error or "")
    assert "Unsupported status" in (staged[6].validation_error or "")


def test_sector_demand_csv_upload_stage_duplicates_and_explicit_import(
    seeded_client: TestClient,
    seeded_db: Session,
    isolated_upload_dir: Path,
) -> None:
    initial_demand_count = len(seeded_db.scalars(select(SectorDemand)).all())
    # Capture an existing seeded 2024-01 record for Algiers ('16', services) to verify no overwrite
    seeded_row = seeded_db.scalar(
        select(SectorDemand).where(
            SectorDemand.wilaya_code == "16",
            SectorDemand.sector == "services",
            SectorDemand.period_start == __import__("datetime").date(2024, 1, 1),
        )
    )
    assert seeded_row is not None
    original_seeded_val = seeded_row.value
    original_seeded_status = seeded_row.status

    # Custom column headers requiring explicit mapping; includes:
    # - row 1: valid new month 2025-01 in m3 with domestic alias -> services
    # - row 2: valid new month 2025-01 in hm3 for agriculture
    # - row 3: intra-file duplicate of row 1 (same wilaya, period, canonical sector 'services')
    # - row 4: DB duplicate colliding with seeded 2024-01 ('16', services)
    # - row 5: invalid row (negative value)
    csv_body = (
        "w_code;month_ym;usage_type;amt;uom;prov_status;note\n"
        "16;2025-01;domestic;2500000;m3;OBSERVED;Metered municipal\n"
        "16;2025-01;agriculture;3.75;hm3;ESTIMATED;Irrigation estimate\n"
        "16;2025-01;services;1.0;Mm3;OBSERVED;Intra-file duplicate\n"
        "16;2024-01;services;999.0;Mm3;OBSERVED;Collides with seeded demo data\n"
        "16;2025-02;industry;-10;Mm3;OBSERVED;Negative demand\n"
    ).encode("utf-8")

    # 1. Upload CSV
    up_resp = seeded_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("algiers_2025_demands.csv", csv_body, "text/csv")},
        data={"category": "sector_demand", "source_name": "ANRH Algiers Test"},
    )
    assert up_resp.status_code == 201
    up_body = up_resp.json()
    dataset_id = up_body["id"]
    assert up_body["upload_status"] == "UPLOADED"
    assert up_body["delimiter"] == ";"
    assert up_body["row_count"] == 5
    assert isolated_upload_dir.exists()

    # Cannot import before staging
    premature_import = seeded_client.post(f"/api/v1/datasets/{dataset_id}/import")
    assert premature_import.status_code == 400
    assert premature_import.json()["error"]["code"] == "DOMAIN_ERROR"

    # Domain table untouched before explicit import
    assert len(seeded_db.scalars(select(SectorDemand)).all()) == initial_demand_count

    # 2. Stage with explicit column mapping
    stage_resp = seeded_client.post(
        f"/api/v1/datasets/{dataset_id}/stage",
        json={
            "column_mapping": {
                "wilaya_code": "w_code",
                "period": "month_ym",
                "sector": "usage_type",
                "value": "amt",
                "unit": "uom",
                "status": "prov_status",
                "source_note": "note",
            }
        },
    )
    assert stage_resp.status_code == 200
    st_body = stage_resp.json()
    assert st_body["upload_status"] == "STAGED"
    assert st_body["valid_row_count"] == 4
    assert st_body["error_row_count"] == 1
    assert st_body["duplicate_row_count"] == 2
    assert st_body["importable_row_count"] == 2

    rows_by_num = {r["row_number"]: r for r in st_body["rows"]}
    # Row 1: m3 converted to Mm3 while preserving original value/unit and original_sector
    assert rows_by_num[1]["variable"] == "services"
    assert rows_by_num[1]["original_variable"] == "domestic"
    assert rows_by_num[1]["value_canonical"] == pytest.approx(2.5)
    assert rows_by_num[1]["unit_canonical"] == "Mm3"
    assert rows_by_num[1]["original_value"] == pytest.approx(2_500_000.0)
    assert rows_by_num[1]["original_unit"] == "m3"
    assert rows_by_num[1]["is_duplicate"] is False

    # Row 2: hm3 -> Mm3
    assert rows_by_num[2]["value_canonical"] == pytest.approx(3.75)
    assert rows_by_num[2]["original_unit"] == "hm3"

    # Rows 3 & 4: duplicates flagged
    assert rows_by_num[3]["is_duplicate"] is True
    assert rows_by_num[4]["is_duplicate"] is True

    # Row 5: validation error flagged
    assert rows_by_num[5]["is_valid"] is False
    assert "non-negative" in rows_by_num[5]["validation_error"]

    # Still NOT in SectorDemand until explicit import confirmation
    assert len(seeded_db.scalars(select(SectorDemand)).all()) == initial_demand_count

    # 3. Default import rejects when validation errors exist unless import_valid_only=True
    strict_import = seeded_client.post(f"/api/v1/datasets/{dataset_id}/import")
    assert strict_import.status_code == 422
    assert strict_import.json()["error"]["code"] == "VALIDATION_ERROR"

    # Rejects if skip_duplicates=False
    dup_block = seeded_client.post(
        f"/api/v1/datasets/{dataset_id}/import",
        json={"import_valid_only": True, "skip_duplicates": False},
    )
    assert dup_block.status_code == 409
    assert dup_block.json()["error"]["code"] == "CONFLICT"

    # 4. Confirm import of valid non-duplicate rows
    imp_resp = seeded_client.post(
        f"/api/v1/datasets/{dataset_id}/import",
        json={"import_valid_only": True, "skip_duplicates": True},
    )
    assert imp_resp.status_code == 200
    imp_body = imp_resp.json()
    assert imp_body["upload_status"] == "IMPORTED"
    assert imp_body["imported_count"] == 2
    assert imp_body["skipped_duplicate_count"] == 2
    assert imp_body["skipped_invalid_count"] == 1

    # Re-import is blocked (409)
    re_imp = seeded_client.post(f"/api/v1/datasets/{dataset_id}/import")
    assert re_imp.status_code == 409

    # Verify seeded project data was NEVER overwritten
    seeded_db.expire_all()
    check_seeded = seeded_db.get(SectorDemand, seeded_row.id)
    assert check_seeded is not None
    assert check_seeded.value == pytest.approx(original_seeded_val)
    assert check_seeded.status == original_seeded_status

    # Verify imported rows exist in SectorDemand and are visible via GET /api/v1/demand
    dem_resp = seeded_client.get("/api/v1/demand?wilaya=16&from=2025-01&to=2025-01")
    assert dem_resp.status_code == 200
    dem_body = dem_resp.json()
    assert dem_body["total_mm3"] == pytest.approx(6.25)
    assert dem_body["items"][0]["by_sector"]["services"] == pytest.approx(2.5)
    assert dem_body["items"][0]["by_sector"]["agriculture"] == pytest.approx(3.75)


def test_reservoir_observation_csv_upload_stage_import_and_list(
    seeded_client: TestClient,
    seeded_db: Session,
    isolated_upload_dir: Path,
) -> None:
    initial_obs_count = len(seeded_db.scalars(select(Observation)).all())

    # Canonical headers auto-mapped; includes m3 conversion, DB duplicate, and unknown asset error
    csv_body = (
        "asset_code,period,variable,value,unit,status,source_note\n"
        "AST-SIM-01,2025-02,storage,88500000,m3,OBSERVED,Gauge reading\n"
        "AST-SIM-01,2025-02,inflow,11.2,hm3,OBSERVED,Weir measurement\n"
        "AST-SIM-01,2024-01,storage,50.0,Mm3,OBSERVED,Collides with seeded 2024-01 storage\n"
        "AST-UNKNOWN,2025-02,storage,10.0,Mm3,OBSERVED,Unknown asset\n"
    ).encode("utf-8")

    up_resp = seeded_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("reservoir_obs_2025.csv", csv_body, "text/csv")},
        data={"category": "reservoir_observation"},
    )
    assert up_resp.status_code == 201
    dataset_id = up_resp.json()["id"]

    # Stage with auto-suggested mapping
    stage_resp = seeded_client.post(f"/api/v1/datasets/{dataset_id}/stage")
    assert stage_resp.status_code == 200
    st = stage_resp.json()
    assert st["valid_row_count"] == 3
    assert st["error_row_count"] == 1
    assert st["duplicate_row_count"] == 1
    assert st["importable_row_count"] == 2
    assert st["rows"][0]["value_canonical"] == pytest.approx(88.5)
    assert st["rows"][0]["original_value"] == pytest.approx(88_500_000.0)
    assert st["rows"][0]["original_unit"] == "m3"
    assert st["rows"][2]["is_duplicate"] is True
    assert st["rows"][3]["is_valid"] is False
    assert "Unknown asset_code" in st["rows"][3]["validation_error"]

    # Import valid non-duplicates
    imp_resp = seeded_client.post(
        f"/api/v1/datasets/{dataset_id}/import",
        json={"import_valid_only": True, "skip_duplicates": True},
    )
    assert imp_resp.status_code == 200
    assert imp_resp.json()["imported_count"] == 2
    assert len(seeded_db.scalars(select(Observation)).all()) == initial_obs_count + 2

    # Verify list & detail endpoints
    list_resp = seeded_client.get("/api/v1/datasets?category=reservoir_observation")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["upload_status"] == "IMPORTED"

    detail_resp = seeded_client.get(f"/api/v1/datasets/{dataset_id}?only_errors=true")
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["rows"]) == 1
    assert detail_resp.json()["rows"][0]["row_number"] == 4

    # Verify imported observation preserves original_value & original_unit via GET /api/v1/observations
    obs_resp = seeded_client.get("/api/v1/observations?variable=storage")
    assert obs_resp.status_code == 200
    matching = [
        item
        for item in obs_resp.json()["items"]
        if item["asset_code"] == "AST-SIM-01" and item["period_start"] == "2025-02-01"
    ]
    assert len(matching) == 1
    assert matching[0]["value"] == pytest.approx(88.5)
    assert matching[0]["unit"] == "Mm3"
    assert matching[0]["original_value"] == pytest.approx(88_500_000.0)
    assert matching[0]["original_unit"] == "m3"
    assert matching[0]["status"] == DataStatus.OBSERVED.value


def test_csv_api_upload_and_mapping_error_envelopes(
    seeded_client: TestClient,
    isolated_upload_dir: Path,
) -> None:
    # 1. Invalid extension via API returns 422 VALIDATION_ERROR
    bad_ext = seeded_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("notes.txt", b"a,b\n1,2\n", "text/plain")},
        data={"category": "sector_demand"},
    )
    assert bad_ext.status_code == 422
    assert bad_ext.json()["error"]["code"] == "VALIDATION_ERROR"

    # 2. Empty CSV via API returns 422 VALIDATION_ERROR
    empty_csv = seeded_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("empty.csv", b"", "text/csv")},
        data={"category": "sector_demand"},
    )
    assert empty_csv.status_code == 422
    assert empty_csv.json()["error"]["code"] == "VALIDATION_ERROR"

    # 3. Unmapped custom headers fail cleanly at /stage with 422 VALIDATION_ERROR
    up = seeded_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("weird.csv", b"colA,colB\n16,2025-01\n", "text/csv")},
        data={"category": "sector_demand"},
    )
    assert up.status_code == 201
    ds_id = up.json()["id"]

    bad_stage = seeded_client.post(f"/api/v1/datasets/{ds_id}/stage")
    assert bad_stage.status_code == 422
    assert bad_stage.json()["error"]["code"] == "VALIDATION_ERROR"

