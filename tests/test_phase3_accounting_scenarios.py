"""Phase 3 tests: pure accounting invariants, edge cases, demand API, and scenario simulation."""

import sys
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.accounting.aggregation import (
    compute_national_accounting_snapshot,
    compute_wilaya_accounting_snapshot,
)
from app.accounting.balance import (
    MonthlyBalanceInput,
    apply_inflow_case,
    compute_coverage_percentage,
    compute_monthly_water_balance,
    estimate_depletion_window_months,
)
from app.core.constants import InflowCase, Sector
from app.demand.domain import apply_sector_pct_changes, normalize_sector_name
from app.resources.domain import AssetRecord, ServiceShareRecord, TransferRecord


def test_accounting_module_is_pure_no_http_no_db() -> None:
    # Ensure importing accounting modules never requires FastAPI or SQLAlchemy in their dependencies
    import app.accounting.aggregation as agg_mod
    import app.accounting.balance as bal_mod

    for mod in (agg_mod, bal_mod):
        source = open(mod.__file__, encoding="utf-8").read()
        assert "sqlalchemy" not in source.lower()
        assert "fastapi" not in source.lower()
        assert "starlette" not in source.lower()
    assert "app.accounting.balance" in sys.modules


def test_water_balance_edge_cases() -> None:
    # 1. Zero supply
    zero_sup = compute_monthly_water_balance(
        MonthlyBalanceInput(gross_supply_mm3=0.0, demand_mm3=10.0, loss_fraction=0.1)
    )
    assert zero_sup.net_supply_after_loss_mm3 == 0.0
    assert zero_sup.delivered_mm3 == 0.0
    assert zero_sup.shortage_mm3 == pytest.approx(10.0)
    assert zero_sup.coverage_pct == pytest.approx(0.0)

    # 2. Zero demand (coverage_pct stays None rather than inventing a division-by-zero %)
    zero_dem = compute_monthly_water_balance(
        MonthlyBalanceInput(gross_supply_mm3=12.0, demand_mm3=0.0, loss_fraction=0.0)
    )
    assert zero_dem.delivered_mm3 == 0.0
    assert zero_dem.shortage_mm3 == 0.0
    assert zero_dem.surplus_mm3 == pytest.approx(12.0)
    assert zero_dem.coverage_pct is None

    # 3. Supply below demand (with 20% loss)
    below = compute_monthly_water_balance(
        MonthlyBalanceInput(gross_supply_mm3=10.0, demand_mm3=12.0, loss_fraction=0.2)
    )
    assert below.net_supply_after_loss_mm3 == pytest.approx(8.0)
    assert below.distribution_loss_mm3 == pytest.approx(2.0)
    assert below.delivered_mm3 == pytest.approx(8.0)
    assert below.shortage_mm3 == pytest.approx(4.0)
    assert below.coverage_pct == pytest.approx(66.67)

    # 4. Supply above demand with reservoir storage capacity cap & spill
    above = compute_monthly_water_balance(
        MonthlyBalanceInput(
            gross_supply_mm3=25.0,
            demand_mm3=10.0,
            initial_storage_mm3=95.0,
            storage_capacity_mm3=100.0,
            dead_storage_mm3=10.0,
            loss_fraction=0.0,
        )
    )
    assert above.delivered_mm3 == pytest.approx(10.0)
    assert above.shortage_mm3 == pytest.approx(0.0)
    assert above.surplus_mm3 == pytest.approx(15.0)
    assert above.coverage_pct == pytest.approx(100.0)
    assert above.end_storage_mm3 == pytest.approx(100.0)
    assert above.spill_mm3 == pytest.approx(10.0)

    # 5. Missing supply stays missing (None, never replaced by 0)
    miss_sup = compute_monthly_water_balance(
        MonthlyBalanceInput(gross_supply_mm3=None, demand_mm3=10.0)
    )
    assert miss_sup.available_gross_supply_mm3 is None
    assert miss_sup.net_supply_after_loss_mm3 is None
    assert miss_sup.delivered_mm3 is None
    assert miss_sup.shortage_mm3 is None
    assert miss_sup.coverage_pct is None

    # 6. Missing demand stays missing (None, never replaced by 0)
    miss_dem = compute_monthly_water_balance(
        MonthlyBalanceInput(gross_supply_mm3=10.0, demand_mm3=None, loss_fraction=0.1)
    )
    assert miss_dem.net_supply_after_loss_mm3 == pytest.approx(9.0)
    assert miss_dem.demand_mm3 is None
    assert miss_dem.delivered_mm3 is None
    assert miss_dem.shortage_mm3 is None
    assert miss_dem.coverage_pct is None


def test_inflow_regimes_and_depletion_window() -> None:
    assert apply_inflow_case(10.0, InflowCase.LOW) == pytest.approx(8.0)
    assert apply_inflow_case(10.0, InflowCase.CENTRAL) == pytest.approx(10.0)
    assert apply_inflow_case(10.0, InflowCase.HIGH) == pytest.approx(12.0)
    assert apply_inflow_case(None, InflowCase.LOW) is None

    # Drawdown of 5 Mm3/month from 50 Mm3 toward dead storage 10 Mm3 => 8 months total
    assert estimate_depletion_window_months(50.0, [45.0, 40.0], dead_storage_mm3=10.0) == 8
    # Non-depleting storage => None
    assert estimate_depletion_window_months(50.0, [52.0, 55.0], dead_storage_mm3=10.0) is None
    # Missing storage => None
    assert estimate_depletion_window_months(None, [None, None]) is None
    assert compute_coverage_percentage(None, 10.0) is None


def test_pure_accounting_double_counting_invariants() -> None:
    p1, p2 = date(2024, 1, 1), date(2024, 1, 31)
    asset_shared = AssetRecord(
        id=1,
        code="AST-A",
        name="Shared Dam",
        asset_type="reservoir",
        host_wilaya_code="35",
        design_capacity_mm3=200.0,
        latest_storage_mm3=120.0,
        latest_production_mm3=None,
        latest_release_mm3=20.0,
    )
    asset_local = AssetRecord(
        id=2,
        code="AST-B",
        name="Algiers Plant",
        asset_type="desalination",
        host_wilaya_code="16",
        design_capacity_mm3=30.0,
        latest_storage_mm3=None,
        latest_production_mm3=10.0,
    )
    shares = [
        ServiceShareRecord(asset_id=1, wilaya_code="35", period_start=p1, period_end=p2, service_share=0.25),
        ServiceShareRecord(asset_id=1, wilaya_code="16", period_start=p1, period_end=p2, service_share=0.75),
        ServiceShareRecord(asset_id=2, wilaya_code="16", period_start=p1, period_end=p2, service_share=1.0),
    ]
    transfers = [TransferRecord(from_wilaya_code="35", to_wilaya_code="16", volume_mm3=2.0, loss_fraction=0.0)]
    assets_by_id = {1: asset_shared, 2: asset_local}

    s35 = compute_wilaya_accounting_snapshot("35", assets_by_id, shares, transfers, demand_mm3=4.0)
    s16 = compute_wilaya_accounting_snapshot("16", assets_by_id, shares, transfers, demand_mm3=30.0)
    s69 = compute_wilaya_accounting_snapshot("69", assets_by_id, shares, transfers, demand_mm3=None)

    assert s35.hosted_capacity_mm3 == pytest.approx(200.0)
    assert s35.hosted_storage_mm3 == pytest.approx(120.0)
    assert s35.served_supply_mm3 == pytest.approx(5.0)
    assert s35.effective_supply_mm3 == pytest.approx(3.0)  # 5 - 2 transfer out
    assert s35.shortage_mm3 == pytest.approx(1.0)

    assert s16.hosted_capacity_mm3 == pytest.approx(30.0)
    assert s16.hosted_storage_mm3 is None
    assert s16.served_supply_mm3 == pytest.approx(25.0)  # 15 + 10
    assert s16.effective_supply_mm3 == pytest.approx(27.0)  # 25 + 2 transfer in
    assert s16.shortage_mm3 == pytest.approx(3.0)

    # Missing wilaya stays None
    assert s69.effective_supply_mm3 is None
    assert s69.demand_mm3 is None
    assert s69.coverage_pct is None

    # National sums unique assets once (even if passed duplicate records)
    nat = compute_national_accounting_snapshot(
        [asset_shared, asset_shared, asset_local],
        shares,
        transfers,
        {"35": 4.0, "16": 30.0, "69": None},
    )
    assert nat.unique_asset_count == 2
    assert nat.total_hosted_capacity_mm3 == pytest.approx(230.0)
    assert nat.total_hosted_storage_mm3 == pytest.approx(120.0)
    assert nat.total_served_supply_mm3 == pytest.approx(30.0)
    assert nat.total_demand_mm3 == pytest.approx(34.0)
    assert nat.total_shortage_mm3 == pytest.approx(4.0)


def test_demand_normalization_and_api(seeded_client: TestClient) -> None:
    assert normalize_sector_name("domestic") == Sector.SERVICES
    assert normalize_sector_name("Agriculture") == Sector.AGRICULTURE
    with pytest.raises(ValueError):
        normalize_sector_name("mining")

    adj = apply_sector_pct_changes(
        {"industry": 10.0, "services": 20.0, "agriculture": 40.0},
        {"agriculture": -25.0, "services": 10.0},
    )
    assert adj == {"industry": 10.0, "services": 22.0, "agriculture": 30.0}
    assert apply_sector_pct_changes(None, {"agriculture": -10.0}) is None

    resp = seeded_client.get("/api/v1/demand?wilaya=16&from=2024-01&to=2024-12")
    assert resp.status_code == 200
    body = resp.json()
    assert body["wilaya_code"] == "16"
    assert body["months_count"] == 12
    assert body["missing_months_count"] == 0
    assert body["total_mm3"] > 0
    assert "SIMULATED" in body["status_badges"]

    # Wilaya with missing demand data stays missing (never 0)
    miss = seeded_client.get("/api/v1/demand?wilaya=69&from=2024-01&to=2024-03")
    assert miss.status_code == 200
    m_body = miss.json()
    assert m_body["total_mm3"] is None
    assert m_body["sector_totals"] is None
    assert m_body["missing_months_count"] == 3
    assert all(item["missing"] is True and item["total_mm3"] is None for item in m_body["items"])


def test_scenario_create_run_get_across_scopes(seeded_client: TestClient) -> None:
    # 1. Single wilaya scenario with drought inflow ('low') and agricultural reduction
    create_resp = seeded_client.post(
        "/api/v1/scenarios",
        json={
            "name": "Algiers Summer Stress Test",
            "description": "Low inflow with -15% agriculture demand and 10% network loss",
            "scope_type": "wilaya",
            "wilaya_codes": ["16"],
            "period_from": "2024-01",
            "period_to": "2024-12",
            "inflow_case": "low",
            "sector_demand_pct_changes": {"agriculture": -15.0, "services": 5.0},
            "loss_fraction": 0.10,
            "extra_supply_mm3": 2.0,
            "supply_cut_mm3": 0.5,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    scen_id = created["id"]
    assert created["run_status"] == "CREATED"
    assert created["results"] is None

    run_resp = seeded_client.post(f"/api/v1/scenarios/{scen_id}/run")
    assert run_resp.status_code == 200
    ran = run_resp.json()
    assert ran["run_status"] == "COMPLETED"
    res = ran["results"]
    assert res is not None
    assert len(res["monthly"]) == 12
    # Algiers ('16') hosts no reservoir (storage is counted only at host wilayas), so storage stays None
    assert res["storage_range"]["low_end_mm3"] is None
    assert "agriculture" in res["sector_effects"]
    assert res["sector_effects"]["agriculture"]["pct_change"] == -15.0
    assert res["sector_effects"]["agriculture"]["delta_mm3"] < 0
    assert "SIMULATED" in res["status_badges"]
    assert res["data_provenance"]["wilayas_covered"] == ["16"]

    # GET retrieves persisted results consistently
    get_resp = seeded_client.get(f"/api/v1/scenarios/{scen_id}")
    assert get_resp.status_code == 200
    fetched = get_resp.json()
    assert fetched["run_status"] == "COMPLETED"
    assert fetched["results"]["scenario"]["total_demand_mm3"] == pytest.approx(
        res["scenario"]["total_demand_mm3"]
    )
    assert fetched["results"]["shortage"]["total_shortage_mm3"] == pytest.approx(
        res["shortage"]["total_shortage_mm3"]
    )

    # 1b. Reservoir-hosting wilaya ('35') produces full low/central/high storage range
    w35_scen = seeded_client.post(
        "/api/v1/scenarios",
        json={
            "name": "Boumerdes Reservoir Stress Test",
            "scope_type": "wilaya",
            "wilaya_codes": ["35"],
            "period_from": "2024-01",
            "period_to": "2024-12",
            "inflow_case": "low",
            "loss_fraction": 0.15,
            "supply_cut_mm3": 2.0,
        },
    )
    assert w35_scen.status_code == 201
    w35_run = seeded_client.post(f"/api/v1/scenarios/{w35_scen.json()['id']}/run")
    assert w35_run.status_code == 200
    w35_res = w35_run.json()["results"]
    assert (
        w35_res["storage_range"]["low_end_mm3"]
        <= w35_res["storage_range"]["central_end_mm3"]
        <= w35_res["storage_range"]["high_end_mm3"]
    )

    # 2. Group & national scope scenarios
    grp = seeded_client.post(
        "/api/v1/scenarios",
        json={
            "name": "North-Center Cluster",
            "scope_type": "group",
            "wilaya_codes": ["16", "35", "09"],
            "period_from": "2024-06",
            "period_to": "2024-09",
            "inflow_case": "central",
            "loss_fraction": 0.12,
        },
    )
    assert grp.status_code == 201
    grp_run = seeded_client.post(f"/api/v1/scenarios/{grp.json()['id']}/run")
    assert grp_run.status_code == 200
    grp_res = grp_run.json()["results"]
    assert len(grp_res["monthly"]) == 4
    assert (
        grp_res["storage_range"]["low_end_mm3"]
        <= grp_res["storage_range"]["central_end_mm3"]
        <= grp_res["storage_range"]["high_end_mm3"]
    )

    nat = seeded_client.post(
        "/api/v1/scenarios",
        json={
            "name": "National Baseline Run",
            "scope_type": "national",
            "wilaya_codes": [],
            "period_from": "2024-01",
            "period_to": "2024-03",
            "inflow_case": "high",
            "loss_fraction": 0.15,
        },
    )
    assert nat.status_code == 201
    nat_run = seeded_client.post(f"/api/v1/scenarios/{nat.json()['id']}/run")
    assert nat_run.status_code == 200
    nat_res = nat_run.json()["results"]
    assert len(nat_res["data_provenance"]["wilayas_missing_data"]) > 0

    # 3. Missing-data wilaya scenario keeps metrics as None (never fabricates 0)
    miss_scen = seeded_client.post(
        "/api/v1/scenarios",
        json={
            "name": "Missing Data Wilaya 69",
            "scope_type": "wilaya",
            "wilaya_codes": ["69"],
            "period_from": "2024-01",
            "period_to": "2024-03",
        },
    )
    assert miss_scen.status_code == 201
    miss_run = seeded_client.post(f"/api/v1/scenarios/{miss_scen.json()['id']}/run")
    assert miss_run.status_code == 200
    miss_res = miss_run.json()["results"]
    assert miss_res["baseline"]["total_demand_mm3"] is None
    assert miss_res["scenario"]["total_supply_mm3"] is None
    assert miss_res["depletion_window"]["calculable"] is False
    assert miss_res["data_provenance"]["wilayas_missing_data"] == ["69"]
