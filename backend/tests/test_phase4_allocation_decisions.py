"""Phase 4 tests: deterministic allocation methods, comparison API, and decision persistence."""

import pytest
from fastapi.testclient import TestClient

from app.allocation.methods import (
    AllocationInput,
    allocate_optimized,
    allocate_proportional,
    allocate_strict_priority,
    compare_allocation_methods,
)
from app.core.constants import AllocationMethod, DataStatus, Sector


def test_allocation_module_is_pure_no_http_no_db() -> None:
    import app.allocation.methods as methods_mod

    source = open(methods_mod.__file__, encoding="utf-8").read()
    assert "sqlalchemy" not in source.lower()
    assert "fastapi" not in source.lower()
    assert "starlette" not in source.lower()


def test_allocation_determinism_and_supply_cap_invariant() -> None:
    # Repeating-decimal supply / demand edge case that can trigger 1e-6 rounding overflow
    inp = AllocationInput(
        available_supply_mm3=10.0,
        demands_mm3={
            Sector.SERVICES: 7.0,
            Sector.INDUSTRY: 7.0,
            Sector.AGRICULTURE: 7.0,
        },
        min_coverage_pct={Sector.SERVICES: 20.0},
    )

    run1 = compare_allocation_methods(inp)
    run2 = compare_allocation_methods(inp)
    assert run1 == run2

    for res in run1:
        assert res.feasible is True
        assert res.simulation_status == DataStatus.SIMULATED.value
        sector_sum = sum(s.delivered_mm3 for s in res.sectors.values())
        assert sector_sum <= inp.available_supply_mm3 + 1e-12
        assert res.total_delivered_mm3 <= res.supply_total_mm3
        for sec_out in res.sectors.values():
            assert sec_out.delivered_mm3 <= sec_out.demand_mm3
            assert sec_out.delivered_mm3 >= 0.0


def test_allocation_edge_cases_zero_supply_zero_demand_and_below_above() -> None:
    demands = {
        Sector.SERVICES: 10.0,
        Sector.INDUSTRY: 20.0,
        Sector.AGRICULTURE: 30.0,
    }

    # 1. Zero supply
    zero_sup = compare_allocation_methods(
        AllocationInput(available_supply_mm3=0.0, demands_mm3=demands)
    )
    for res in zero_sup:
        assert res.feasible is True
        assert res.total_delivered_mm3 == 0.0
        assert res.total_unmet_mm3 == pytest.approx(60.0)
        assert res.worst_served_coverage_pct == pytest.approx(0.0)
        assert "zero_available_supply" in res.binding_constraints
        for sec_out in res.sectors.values():
            assert sec_out.delivered_mm3 == 0.0
            assert sec_out.coverage_pct == pytest.approx(0.0)

    # 2. Zero demand (coverage stays None rather than dividing by zero)
    zero_dem = compare_allocation_methods(
        AllocationInput(
            available_supply_mm3=25.0,
            demands_mm3={s: 0.0 for s in Sector},
        )
    )
    for res in zero_dem:
        assert res.feasible is True
        assert res.total_demand_mm3 == 0.0
        assert res.total_delivered_mm3 == 0.0
        assert res.worst_served_coverage_pct is None
        assert "zero_total_demand" in res.binding_constraints
        for sec_out in res.sectors.values():
            assert sec_out.coverage_pct is None

    # 3. Supply below demand (30 Mm3 vs 60 Mm3)
    below = {
        r.method: r
        for r in compare_allocation_methods(
            AllocationInput(available_supply_mm3=30.0, demands_mm3=demands)
        )
    }
    prop = below[AllocationMethod.PROPORTIONAL]
    assert prop.sectors[Sector.SERVICES].delivered_mm3 == pytest.approx(5.0)
    assert prop.sectors[Sector.INDUSTRY].delivered_mm3 == pytest.approx(10.0)
    assert prop.sectors[Sector.AGRICULTURE].delivered_mm3 == pytest.approx(15.0)
    assert prop.worst_served_coverage_pct == pytest.approx(50.0)

    prio = below[AllocationMethod.STRICT_PRIORITY]
    assert prio.sectors[Sector.SERVICES].delivered_mm3 == pytest.approx(10.0)
    assert prio.sectors[Sector.INDUSTRY].delivered_mm3 == pytest.approx(20.0)
    assert prio.sectors[Sector.AGRICULTURE].delivered_mm3 == pytest.approx(0.0)
    assert prio.worst_served_coverage_pct == pytest.approx(0.0)
    assert "supply_exhausted_at_agriculture" in prio.binding_constraints

    opt = below[AllocationMethod.OPTIMIZED]
    assert opt.feasible is True
    assert opt.total_delivered_mm3 == pytest.approx(30.0)
    assert opt.sectors[Sector.SERVICES].delivered_mm3 == pytest.approx(10.0)
    # Equity term ensures agriculture is not completely starved compared to pure priority
    assert opt.sectors[Sector.AGRICULTURE].delivered_mm3 > 0.0

    # Custom priority order respected in strict priority
    custom_prio = allocate_strict_priority(
        AllocationInput(
            available_supply_mm3=35.0,
            demands_mm3=demands,
            priority_order=(Sector.AGRICULTURE, Sector.SERVICES, Sector.INDUSTRY),
        )
    )
    assert custom_prio.sectors[Sector.AGRICULTURE].delivered_mm3 == pytest.approx(30.0)
    assert custom_prio.sectors[Sector.SERVICES].delivered_mm3 == pytest.approx(5.0)
    assert custom_prio.sectors[Sector.INDUSTRY].delivered_mm3 == pytest.approx(0.0)

    # 4. Supply above demand (100 Mm3 vs 60 Mm3): never over-delivers past demand
    above = compare_allocation_methods(
        AllocationInput(available_supply_mm3=100.0, demands_mm3=demands)
    )
    for res in above:
        assert res.feasible is True
        assert res.total_delivered_mm3 == pytest.approx(60.0)
        assert res.total_unmet_mm3 == pytest.approx(0.0)
        assert res.worst_served_coverage_pct == pytest.approx(100.0)
        assert "demand_fully_satisfied" in res.binding_constraints


def test_allocation_infeasible_constraints_and_partial_zero_demand() -> None:
    demands = {
        Sector.SERVICES: 10.0,
        Sector.INDUSTRY: 15.0,
        Sector.AGRICULTURE: 25.0,
    }

    # Minimum floor sum (10 + 12 + 10 = 32) > available_supply (20)
    inf_supply = allocate_optimized(
        AllocationInput(
            available_supply_mm3=20.0,
            demands_mm3=demands,
            min_delivered_mm3={
                Sector.SERVICES: 10.0,
                Sector.INDUSTRY: 12.0,
                Sector.AGRICULTURE: 10.0,
            },
        )
    )
    assert inf_supply.feasible is False
    assert inf_supply.simulation_status == "INFEASIBLE"
    assert inf_supply.total_delivered_mm3 == 0.0
    assert "minimum_floors_exceed_available_supply" in inf_supply.binding_constraints

    # Minimum floor exceeds sector demand
    inf_demand = allocate_optimized(
        AllocationInput(
            available_supply_mm3=40.0,
            demands_mm3=demands,
            min_delivered_mm3={Sector.SERVICES: 14.0},
        )
    )
    assert inf_demand.feasible is False
    assert inf_demand.simulation_status == "INFEASIBLE"
    assert "minimum_floor_exceeds_demand:services" in inf_demand.binding_constraints

    # Partial zero demand (industry = 0) keeps industry coverage None
    partial_zero = allocate_proportional(
        AllocationInput(
            available_supply_mm3=10.0,
            demands_mm3={
                Sector.SERVICES: 10.0,
                Sector.INDUSTRY: 0.0,
                Sector.AGRICULTURE: 10.0,
            },
        )
    )
    assert partial_zero.sectors[Sector.INDUSTRY].coverage_pct is None
    assert partial_zero.sectors[Sector.SERVICES].coverage_pct == pytest.approx(50.0)
    assert partial_zero.worst_served_coverage_pct == pytest.approx(50.0)


def test_allocations_compare_api_direct_db_scenario_and_missing(seeded_client: TestClient) -> None:
    # 1. Direct input comparison + persistence + GET retrieval (including zero demand)
    zero_dem_resp = seeded_client.post(
        "/api/v1/allocations/compare",
        json={
            "available_supply_mm3": 15.0,
            "demands_mm3": {"industry": 0.0, "services": 0.0, "agriculture": 0.0},
        },
    )
    assert zero_dem_resp.status_code == 200
    zd_body = zero_dem_resp.json()
    assert zd_body["allocation_run_id"] is not None
    assert zd_body["missing_data"] is False
    assert "SIMULATED" in zd_body["status_badges"]
    assert len(zd_body["results"]) == 3
    for item in zd_body["results"]:
        assert item["worst_served_coverage_pct"] is None
        assert all(sec["coverage_pct"] is None for sec in item["sectors"].values())

    # 2. Infeasible floor via API persists INFEASIBLE status
    inf_resp = seeded_client.post(
        "/api/v1/allocations/compare",
        json={
            "available_supply_mm3": 10.0,
            "demands_mm3": {"industry": 10.0, "services": 10.0, "agriculture": 10.0},
            "min_delivered_mm3": {"services": 8.0, "industry": 8.0},
        },
    )
    assert inf_resp.status_code == 200
    inf_body = inf_resp.json()
    assert "INFEASIBLE" in inf_body["status_badges"]
    opt_item = next(r for r in inf_body["results"] if r["method"] == "optimized")
    assert opt_item["feasible"] is False
    assert opt_item["simulation_status"] == "INFEASIBLE"

    get_inf = seeded_client.get(f"/api/v1/allocations/{inf_body['allocation_run_id']}")
    assert get_inf.status_code == 200
    assert get_inf.json()["allocation_run_id"] == inf_body["allocation_run_id"]
    get_opt = next(r for r in get_inf.json()["results"] if r["method"] == "optimized")
    assert get_opt["feasible"] is False

    # 3. Seeded wilaya DB resolution ('16' Algiers)
    w16_resp = seeded_client.post(
        "/api/v1/allocations/compare",
        json={
            "wilaya_code": "16",
            "period_from": "2024-01",
            "period_to": "2024-03",
        },
    )
    assert w16_resp.status_code == 200
    w16_body = w16_resp.json()
    assert w16_body["missing_data"] is False
    assert w16_body["wilaya_code"] == "16"
    assert w16_body["available_supply_mm3"] > 0
    assert "SIMULATED" in w16_body["status_badges"]
    for item in w16_body["results"]:
        assert item["total_delivered_mm3"] <= w16_body["available_supply_mm3"]

    # 3b. Seeded wilaya DB resolution without period bounds (defaults to latest snapshot)
    w16_latest = seeded_client.post(
        "/api/v1/allocations/compare",
        json={"wilaya_code": "16"},
    )
    assert w16_latest.status_code == 200
    assert w16_latest.json()["missing_data"] is False
    assert w16_latest.json()["available_supply_mm3"] > 0

    # 4. Missing-data wilaya ('69') keeps data missing and does NOT fabricate zeros
    w69_resp = seeded_client.post(
        "/api/v1/allocations/compare",
        json={"wilaya_code": "69", "period_from": "2024-01", "period_to": "2024-03"},
    )
    assert w69_resp.status_code == 200
    w69_body = w69_resp.json()
    assert w69_body["missing_data"] is True
    assert w69_body["allocation_run_id"] is None
    assert w69_body["available_supply_mm3"] is None
    assert w69_body["demands_mm3"] is None
    assert set(w69_body["missing_fields"]) == {"available_supply_mm3", "demands_mm3"}
    assert w69_body["results"] == []

    # 5. Scenario-backed allocation comparison
    scen_create = seeded_client.post(
        "/api/v1/scenarios",
        json={
            "name": "Algiers Drought Allocation Test",
            "scope_type": "wilaya",
            "wilaya_codes": ["16"],
            "period_from": "2024-06",
            "period_to": "2024-08",
            "inflow_case": "low",
        },
    )
    assert scen_create.status_code == 201
    scen_id = scen_create.json()["id"]

    # Running allocation before scenario execution returns 400 DOMAIN_ERROR
    pre_run = seeded_client.post(
        "/api/v1/allocations/compare",
        json={"scenario_id": scen_id},
    )
    assert pre_run.status_code == 400
    assert pre_run.json()["error"]["code"] == "DOMAIN_ERROR"

    assert seeded_client.post(f"/api/v1/scenarios/{scen_id}/run").status_code == 200
    scen_alloc = seeded_client.post(
        "/api/v1/allocations/compare",
        json={"scenario_id": scen_id},
    )
    assert scen_alloc.status_code == 200
    sa_body = scen_alloc.json()
    assert sa_body["scenario_id"] == scen_id
    assert sa_body["wilaya_code"] == "16"
    assert sa_body["missing_data"] is False
    assert len(sa_body["results"]) == 3


def test_decisions_post_get_and_validation(seeded_client: TestClient) -> None:
    # Create scenario + allocation run to link to decision
    scen_id = seeded_client.post(
        "/api/v1/scenarios",
        json={
            "name": "Algiers Summer Plan",
            "scope_type": "wilaya",
            "wilaya_codes": ["16"],
            "period_from": "2024-06",
            "period_to": "2024-08",
        },
    ).json()["id"]
    assert seeded_client.post(f"/api/v1/scenarios/{scen_id}/run").status_code == 200
    alloc_run_id = seeded_client.post(
        "/api/v1/allocations/compare",
        json={"scenario_id": scen_id},
    ).json()["allocation_run_id"]

    # 1. Persist explicit human decision
    post_resp = seeded_client.post(
        "/api/v1/decisions",
        json={
            "wilaya_code": "16",
            "scenario_id": scen_id,
            "allocation_run_id": alloc_run_id,
            "title": "Adopt Optimized Equity Allocation for Summer 2024",
            "chosen_method": "optimized",
            "rationale": "Preserves domestic services while preventing agricultural collapse.",
            "decided_by": "Wilaya Water Director",
            "decision_status": "APPROVED",
            "effective_period_from": "2024-06",
            "effective_period_to": "2024-08",
        },
    )
    assert post_resp.status_code == 201
    created = post_resp.json()
    assert created["wilaya_code"] == "16"
    assert created["scenario_id"] == scen_id
    assert created["allocation_run_id"] == alloc_run_id
    assert created["chosen_method"] == "optimized"
    assert created["decision_status"] == "APPROVED"
    assert created["effective_period_from"] == "2024-06"
    assert created["effective_period_to"] == "2024-08"

    # Second decision for another wilaya ('35')
    post_w35 = seeded_client.post(
        "/api/v1/decisions",
        json={
            "wilaya_code": "35",
            "title": "Maintain Strict Priority in Boumerdes",
            "chosen_method": "strict_priority",
            "rationale": "Protect potable supply during maintenance.",
            "decided_by": "Basin Committee",
            "decision_status": "DRAFT",
        },
    )
    assert post_w35.status_code == 201

    # 2. List & filter decisions
    list_all = seeded_client.get("/api/v1/decisions")
    assert list_all.status_code == 200
    assert list_all.json()["total"] == 2

    list_w16 = seeded_client.get("/api/v1/decisions?wilaya=16&decision_status=APPROVED")
    assert list_w16.status_code == 200
    assert list_w16.json()["total"] == 1
    assert list_w16.json()["items"][0]["id"] == created["id"]

    # 3. Get single decision by ID
    get_one = seeded_client.get(f"/api/v1/decisions/{created['id']}")
    assert get_one.status_code == 200
    assert get_one.json()["title"] == created["title"]

    # 4. Error handling: 404 for unknown references, 422 for invalid inputs
    not_found_dec = seeded_client.get("/api/v1/decisions/99999")
    assert not_found_dec.status_code == 404
    assert not_found_dec.json()["error"]["code"] == "NOT_FOUND"

    bad_ref = seeded_client.post(
        "/api/v1/decisions",
        json={
            "wilaya_code": "16",
            "allocation_run_id": 99999,
            "title": "Bad link",
            "rationale": "Testing 404",
            "decided_by": "Tester",
        },
    )
    assert bad_ref.status_code == 404

    bad_payload = seeded_client.post(
        "/api/v1/decisions",
        json={
            "wilaya_code": "99",
            "title": "   ",
            "rationale": "x",
            "decided_by": "y",
        },
    )
    assert bad_payload.status_code == 422
    assert bad_payload.json()["error"]["code"] == "VALIDATION_ERROR"
