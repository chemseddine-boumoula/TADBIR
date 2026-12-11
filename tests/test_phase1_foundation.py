"""Phase 1 foundation tests: config, DB schema, domain constants, error envelope, and /health."""

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError as PydanticValidationError
from sqlalchemy import Engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.constants import (
    CANONICAL_VOLUME_UNIT,
    PROVISIONAL_SECTOR_ALIASES,
    VALID_WILAYA_CODES,
    VOLUME_TO_MM3_FACTOR,
    DataQuality,
    DataStatus,
    Sector,
)
from app.core.errors import ValidationError, register_exception_handlers
from app.persistence.models import WaterAsset
from app.schemas.common import WilayaCode


class _WilayaModel(BaseModel):
    wilaya_code: WilayaCode


def test_health_endpoint_at_root(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "ok"
    assert payload["service"] == "TADBIR Backend"
    assert payload["version"] == "0.1.0"


def test_health_not_mounted_under_api_v1(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 404
    body = response.json()
    assert set(body.keys()) == {"error"}
    assert body["error"]["code"] == "NOT_FOUND"
    assert isinstance(body["error"]["message"], str)
    assert isinstance(body["error"]["details"], list)


def test_settings_defaults() -> None:
    settings = Settings()
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.database_url.startswith("sqlite:///")


def test_all_required_tables_created(test_engine: Engine) -> None:
    inspector = inspect(test_engine)
    tables = set(inspector.get_table_names())
    expected_tables = {
        "wilayas",
        "sources",
        "dataset_files",
        "dataset_column_mappings",
        "dataset_staging_rows",
        "water_assets",
        "reservoirs",
        "catchments",
        "asset_catchments",
        "service_areas",
        "asset_service_links",
        "transfers",
        "observations",
        "sector_demands",
        "scenarios",
        "scenario_inputs",
        "scenario_results",
        "allocation_runs",
        "allocation_results",
        "decisions",
        "model_inferences",
    }
    assert expected_tables.issubset(tables)


def test_sqlite_foreign_keys_enforced(db_session: Session) -> None:
    bad_asset = WaterAsset(
        code="BAD-ASSET-1",
        name="Orphan Asset",
        asset_type="reservoir",
        host_wilaya_code="99",
        source_id=999,
    )
    db_session.add(bad_asset)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_wilaya_code_validation() -> None:
    assert len(VALID_WILAYA_CODES) == 69
    assert VALID_WILAYA_CODES[0] == "01"
    assert VALID_WILAYA_CODES[-1] == "69"

    assert _WilayaModel(wilaya_code="01").wilaya_code == "01"
    assert _WilayaModel(wilaya_code="16").wilaya_code == "16"
    assert _WilayaModel(wilaya_code="69").wilaya_code == "69"

    for invalid in ("00", "70", "1", "160", "ab", 16, 1):
        with pytest.raises(PydanticValidationError):
            _WilayaModel(wilaya_code=invalid)  # type: ignore[arg-type]


def test_domain_enums_and_units() -> None:
    assert {s.value for s in Sector} == {"industry", "services", "agriculture"}
    assert PROVISIONAL_SECTOR_ALIASES["domestic"] == Sector.SERVICES
    assert {s.value for s in DataStatus} == {"OBSERVED", "ESTIMATED", "SIMULATED", "FORECAST"}
    assert {q.value for q in DataQuality} == {"high", "medium", "low", "unknown"}
    assert CANONICAL_VOLUME_UNIT == "Mm3"
    assert VOLUME_TO_MM3_FACTOR["Mm3"] == 1.0
    assert VOLUME_TO_MM3_FACTOR["hm3"] == 1.0
    assert VOLUME_TO_MM3_FACTOR["m3"] == pytest.approx(1e-6)


def test_standard_error_envelope_for_domain_and_request_validation() -> None:
    from fastapi import FastAPI

    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.post("/check-wilaya")
    def _check(payload: _WilayaModel) -> dict[str, str]:
        return {"wilaya_code": payload.wilaya_code}

    @test_app.get("/domain-fail")
    def _domain_fail() -> None:
        raise ValidationError(
            message="Invalid wilaya code",
            details=[{"field": "wilaya_code", "issue": "not one of 01-69"}],
        )

    with TestClient(test_app) as c:
        r_req = c.post("/check-wilaya", json={"wilaya_code": "99"})
        assert r_req.status_code == 422
        body_req = r_req.json()
        assert body_req["error"]["code"] == "VALIDATION_ERROR"
        assert body_req["error"]["details"][0]["field"] == "wilaya_code"

        r_dom = c.get("/domain-fail")
        assert r_dom.status_code == 422
        assert r_dom.json() == {
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Invalid wilaya code",
                "details": [{"field": "wilaya_code", "issue": "not one of 01-69"}],
            }
        }
