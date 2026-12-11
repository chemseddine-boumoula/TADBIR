"""Phase 2 tests: 69 wilayas, GeoJSON placeholder, assets/observations, and double-counting invariants."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.constants import DataStatus
from app.ingestion.seed import seed_database
from app.persistence.models import Observation, SectorDemand, WaterAsset, Wilaya
from app.resources.domain import (
    AssetRecord,
    ServiceShareRecord,
    TransferRecord,
    aggregate_national_resources,
    compute_served_volume,
    summarize_wilaya_resources,
    validate_asset_period_shares,
    validate_service_shares,
)


def test_seed_is_idempotent_and_strictly_simulated(db_session: Session) -> None:
    first = seed_database(db_session)
    assert first["wilayas_inserted"] == 69
    assert first["assets_inserted"] > 0

    second = seed_database(db_session)
    assert second["wilayas_inserted"] == 0
    assert second["assets_inserted"] == 0

    assert db_session.query(Wilaya).count() == 69
    statuses = {row.status for row in db_session.query(Observation).all()}
    assert statuses == {DataStatus.SIMULATED.value}
    demand_statuses = {row.status for row in db_session.query(SectorDemand).all()}
    assert demand_statuses == {DataStatus.SIMULATED.value}


def test_service_share_and_double_counting_invariants() -> None:
    validate_service_shares([0.65, 0.25, 0.10])

    with pytest.raises(ValueError):
        validate_service_shares([0.6, 0.3])  # sums to 0.9 != 1.0

    with pytest.raises(ValueError):
        validate_service_shares([0.7, 0.4])  # sums to 1.1 > 1.0

    with pytest.raises(ValueError):
        validate_service_shares([-0.1, 1.1])

    assert compute_served_volume(20.0, 0.25) == pytest.approx(5.0)
    assert compute_served_volume(None, 0.25) is None

    # Asset 1 hosted in '35' (capacity=100, storage=80, release=20)
    # serves '16' (0.60) and '35' (0.40)
    asset = AssetRecord(
        id=1,
        code="AST-1",
        name="Shared Dam",
        asset_type="reservoir",
        host_wilaya_code="35",
        design_capacity_mm3=100.0,
        latest_storage_mm3=80.0,
        latest_production_mm3=None,
        latest_release_mm3=20.0,
    )
    p1, p2 = date(2024, 1, 1), date(2024, 12, 31)
    shares = [
        ServiceShareRecord(asset_id=1, wilaya_code="16", period_start=p1, period_end=p2, service_share=0.60),
        ServiceShareRecord(asset_id=1, wilaya_code="35", period_start=p1, period_end=p2, service_share=0.40),
    ]
    validate_asset_period_shares(shares)

    transfers = [TransferRecord(from_wilaya_code="35", to_wilaya_code="16", volume_mm3=3.0, loss_fraction=0.0)]
    assets_by_id = {1: asset}

    w35 = summarize_wilaya_resources("35", assets_by_id, shares, transfers)
    w16 = summarize_wilaya_resources("16", assets_by_id, shares, transfers)

    # Host counts capacity & storage once; non-host has None hosted capacity/storage
    assert w35.hosted_capacity_mm3 == pytest.approx(100.0)
    assert w35.hosted_storage_mm3 == pytest.approx(80.0)
    assert w16.hosted_capacity_mm3 is None
    assert w16.hosted_storage_mm3 is None

    # Served volumes = 20 * share; transfer subtracted from 35 and added to 16 once
    assert w35.served_volume_mm3 == pytest.approx(8.0)
    assert w16.served_volume_mm3 == pytest.approx(12.0)
    assert w35.net_transfer_mm3 == pytest.approx(-3.0)
    assert w16.net_transfer_mm3 == pytest.approx(3.0)
    assert w35.effective_available_supply_mm3 == pytest.approx(5.0)
    assert w16.effective_available_supply_mm3 == pytest.approx(15.0)

    # National sums unique asset once (even if passed duplicate AssetRecord entries)
    nat = aggregate_national_resources([asset, asset], shares, transfers)
    assert nat.unique_asset_count == 1
    assert nat.total_hosted_capacity_mm3 == pytest.approx(100.0)
    assert nat.total_hosted_storage_mm3 == pytest.approx(80.0)
    assert nat.total_served_volume_mm3 == pytest.approx(20.0)


def test_overview_and_wilayas_endpoints(seeded_client: TestClient, seeded_db: Session) -> None:
    resp = seeded_client.get("/api/v1/overview?layer=coverage")
    assert resp.status_code == 200
    data = resp.json()
    assert data["layer"] == "coverage"
    assert data["unit"] == "Mm3"
    assert data["national"]["wilayas_total"] == 69
    assert data["national"]["unique_asset_count"] == seeded_db.query(WaterAsset).count()
    assert data["national"]["wilayas_missing_data"] > 0
    assert len(data["wilayas"]) == 69
    assert "SIMULATED" in data["status_badges"]

    bad_layer = seeded_client.get("/api/v1/overview?layer=invalid")
    assert bad_layer.status_code == 422
    assert bad_layer.json()["error"]["code"] == "VALIDATION_ERROR"

    w_list = seeded_client.get("/api/v1/wilayas")
    assert w_list.status_code == 200
    assert w_list.json()["total"] == 69
    assert w_list.json()["items"][0]["code"] == "01"
    assert w_list.json()["items"][-1]["code"] == "69"


def test_wilaya_profile_hosted_vs_served_and_missing_data(seeded_client: TestClient) -> None:
    # Wilaya 16 hosts AST-SIM-03 (desalination) and is served by AST-SIM-01, AST-SIM-02, AST-SIM-03
    r16 = seeded_client.get("/api/v1/wilayas/16")
    assert r16.status_code == 200
    p16 = r16.json()
    assert p16["code"] == "16"
    assert len(p16["hosted_assets"]) == 1
    assert len(p16["served_assets"]) == 3
    assert p16["resources"]["hosted_asset_count"] == 1
    assert p16["resources"]["served_asset_count"] == 3
    assert p16["latest_demand"] is not None
    assert p16["coverage_pct"] is not None
    assert "SIMULATED" in p16["status_badges"]

    # Wilaya 69 has no seeded assets or demand -> missing stays missing (None)
    r69 = seeded_client.get("/api/v1/wilayas/69")
    assert r69.status_code == 200
    p69 = r69.json()
    assert p69["code"] == "69"
    assert p69["hosted_assets"] == []
    assert p69["served_assets"] == []
    assert p69["latest_demand"] is None
    assert p69["coverage_pct"] is None

    # Invalid wilaya codes rejected with standardized error
    for bad_code in ("00", "70", "1"):
        err = seeded_client.get(f"/api/v1/wilayas/{bad_code}")
        assert err.status_code == 422
        assert err.json()["error"]["code"] == "VALIDATION_ERROR"


def test_geo_assets_and_observations_endpoints(seeded_client: TestClient) -> None:
    geo = seeded_client.get("/api/v1/geo/wilayas?layer=coverage")
    assert geo.status_code == 200
    geo_body = geo.json()
    assert geo_body["type"] == "FeatureCollection"
    assert geo_body["is_placeholder"] is True
    assert len(geo_body["features"]) == 69
    assert geo_body["features"][0]["properties"]["geometry_status"] == "placeholder"

    hosted = seeded_client.get("/api/v1/assets?wilaya=16&role=hosted")
    assert hosted.status_code == 200
    assert hosted.json()["total"] == 1
    assert hosted.json()["items"][0]["host_wilaya_code"] == "16"

    serves = seeded_client.get("/api/v1/assets?wilaya=16&role=serves")
    assert serves.status_code == 200
    assert serves.json()["total"] == 3

    # Query observations for a reservoir asset
    reservoir_id = seeded_client.get("/api/v1/assets?wilaya=35&role=hosted").json()["items"][0]["id"]
    obs = seeded_client.get(f"/api/v1/observations?asset_id={reservoir_id}&variable=storage")
    assert obs.status_code == 200
    obs_body = obs.json()
    assert obs_body["total"] == 12
    sample = obs_body["items"][0]
    assert sample["unit"] == "Mm3"
    assert sample["status"] == "SIMULATED"
    assert sample["variable"] == "storage"
    assert "source_id" in sample and "quality" in sample
