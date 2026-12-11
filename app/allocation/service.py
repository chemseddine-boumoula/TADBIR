"""Allocation comparison orchestration and persistence service."""

import json
from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.allocation.methods import (
    DEFAULT_PRIORITY_ORDER,
    AllocationInput,
    AllocationMethodResult,
    compare_allocation_methods,
)
from app.core.constants import (
    CANONICAL_VOLUME_UNIT,
    AllocationMethod,
    DataStatus,
    Sector,
)
from app.core.errors import DomainError, NotFoundError, ValidationError
from app.core.periods import format_year_month, iter_months, parse_year_month
from app.persistence.models import AllocationResult, AllocationRun, Observation, Scenario
from app.persistence.repositories import (
    AllocationRepository,
    ResourceRepository,
    ScenarioRepository,
    WilayaRepository,
)
from app.resources.domain import compute_served_volume, summarize_wilaya_resources
from app.resources.service import ResourceService, latest_demands_by_wilaya
from app.schemas.allocations import (
    AllocationCompareRequest,
    AllocationCompareResponse,
    AllocationMethodComparisonItem,
    SectorAllocationItem,
)
from app.schemas.common import SectorBreakdown


def _parse_period_or_raise(raw: str, field_name: str) -> tuple[date, date]:
    try:
        return parse_year_month(raw)
    except ValueError as exc:
        raise ValidationError(
            message="Invalid period format",
            details=[{"field": field_name, "issue": str(exc)}],
        ) from exc


def _resolve_period_bounds(
    period_from: str | None,
    period_to: str | None,
) -> tuple[date | None, date | None]:
    if period_from is None and period_to is None:
        return None, None
    start_bounds = _parse_period_or_raise(period_from or period_to, "period_from")  # type: ignore[arg-type]
    end_bounds = _parse_period_or_raise(period_to or period_from, "period_to")  # type: ignore[arg-type]
    if end_bounds[1] < start_bounds[0]:
        raise ValidationError(
            message="Invalid period range",
            details=[{"field": "period_to", "issue": "must be greater than or equal to period_from"}],
        )
    return start_bounds[0], end_bounds[1]


class AllocationService:
    """Service coordinating water-allocation comparison and run persistence."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.allocation_repo = AllocationRepository(db)
        self.resource_repo = ResourceRepository(db)
        self.scenario_repo = ScenarioRepository(db)
        self.wilaya_repo = WilayaRepository(db)

    def _resolve_from_scenario(
        self,
        scenario: Scenario,
        p_start: date | None,
        p_end: date | None,
    ) -> tuple[float | None, dict[Sector, float] | None, date, date]:
        if scenario.run_status != "COMPLETED" or not scenario.results:
            raise DomainError(
                message=f"Scenario {scenario.id} must be run before comparing allocations",
                details=[{"field": "scenario_id", "issue": "scenario has no completed results"}],
            )

        rows = sorted(scenario.results, key=lambda r: r.period_start)
        if p_start is not None and p_end is not None:
            rows = [r for r in rows if p_start <= r.period_start and r.period_end <= p_end]
            eff_start, eff_end = p_start, p_end
        else:
            eff_start = scenario.period_start
            eff_end = scenario.period_end

        supply_vals = [r.scenario_supply_mm3 for r in rows if r.scenario_supply_mm3 is not None]
        supply: float | None = round(sum(supply_vals), 6) if supply_vals else None

        demand_rows = [
            r
            for r in rows
            if any(
                val is not None
                for val in (r.industry_demand_mm3, r.services_demand_mm3, r.agriculture_demand_mm3)
            )
        ]
        if not demand_rows:
            demands: dict[Sector, float] | None = None
        else:
            demands = {
                Sector.INDUSTRY: round(sum(r.industry_demand_mm3 or 0.0 for r in demand_rows), 6),
                Sector.SERVICES: round(sum(r.services_demand_mm3 or 0.0 for r in demand_rows), 6),
                Sector.AGRICULTURE: round(sum(r.agriculture_demand_mm3 or 0.0 for r in demand_rows), 6),
            }
        return supply, demands, eff_start, eff_end

    def _resolve_from_wilaya(
        self,
        wilaya_code: str,
        p_start: date | None,
        p_end: date | None,
    ) -> tuple[float | None, dict[Sector, float] | None, date, date]:
        if p_start is not None and p_end is not None:
            demand_rows = self.resource_repo.list_demands(
                wilaya_code=wilaya_code,
                period_from=p_start,
                period_to=p_end,
            )
            if not demand_rows:
                demands: dict[Sector, float] | None = None
            else:
                dem_map = {s: 0.0 for s in Sector}
                for row in demand_rows:
                    sec = Sector(row.sector)
                    dem_map[sec] = round(dem_map[sec] + row.value, 6)
                demands = dem_map

            links = self.resource_repo.list_service_links(wilaya_code=wilaya_code)
            latest_period_by_asset: dict[int, tuple[date, date]] = {}
            for lnk in links:
                key = (lnk.period_start, lnk.period_end)
                if lnk.asset_id not in latest_period_by_asset or key > latest_period_by_asset[lnk.asset_id]:
                    latest_period_by_asset[lnk.asset_id] = key
            asset_shares = {
                lnk.asset_id: lnk.service_share
                for lnk in links
                if (lnk.period_start, lnk.period_end) == latest_period_by_asset[lnk.asset_id]
            }

            obs_rows = self.resource_repo.list_observations(period_from=p_start, period_to=p_end)
            obs_lookup: dict[tuple[date, int, str], Observation] = {
                (obs.period_start, obs.asset_id, obs.variable): obs
                for obs in obs_rows
                if obs.asset_id in asset_shares
            }
            transfers = self.resource_repo.list_transfers(
                wilaya_code=wilaya_code,
                period_start=p_start,
                period_end=p_end,
            )
            net_transfer_by_month: dict[date, float] = defaultdict(float)
            has_in_transfer = False
            for tr in transfers:
                if tr.to_wilaya_code == wilaya_code:
                    net_transfer_by_month[tr.period_start] += tr.volume_mm3 * (1.0 - tr.loss_fraction)
                    has_in_transfer = True
                elif tr.from_wilaya_code == wilaya_code:
                    net_transfer_by_month[tr.period_start] -= tr.volume_mm3

            supply_parts: list[float] = []
            for m_start, _m_end in iter_months(p_start, p_end):
                for asset_id, share in asset_shares.items():
                    chosen = (
                        obs_lookup.get((m_start, asset_id, "production"))
                        or obs_lookup.get((m_start, asset_id, "inflow"))
                        or obs_lookup.get((m_start, asset_id, "release"))
                    )
                    if chosen is not None:
                        vol = compute_served_volume(chosen.value, share)
                        if vol is not None:
                            supply_parts.append(vol)

            if not supply_parts and not has_in_transfer:
                supply: float | None = None
            else:
                total_net_tr = sum(net_transfer_by_month.values())
                supply = round(max(0.0, sum(supply_parts) + total_net_tr), 6)

            return supply, demands, p_start, p_end

        # Default to latest snapshot for the wilaya
        assets_by_id, shares, transfers, *_ = ResourceService(self.db).build_domain_snapshot()
        summary = summarize_wilaya_resources(wilaya_code, assets_by_id, shares, transfers)
        supply = summary.effective_available_supply_mm3

        latest_demands = latest_demands_by_wilaya(self.resource_repo.list_demands(wilaya_code=wilaya_code))
        latest = latest_demands.get(wilaya_code)
        if latest is None:
            demands = None
            eff_start, eff_end = parse_year_month(format_year_month(date.today()))
        else:
            demands = {sec: latest.by_sector.for_sector(sec) for sec in Sector}
            eff_start, eff_end = latest.period_start, latest.period_end
        return supply, demands, eff_start, eff_end

    def compare_and_persist(self, payload: AllocationCompareRequest) -> AllocationCompareResponse:
        """Resolve inputs, run deterministic allocation methods, and persist when complete."""
        p_start, p_end = _resolve_period_bounds(payload.period_from, payload.period_to)
        wilaya_code = payload.wilaya_code
        scenario: Scenario | None = None

        if wilaya_code is not None and self.wilaya_repo.get_by_code(wilaya_code) is None:
            raise NotFoundError(
                message=f"Wilaya {wilaya_code} not found",
                details=[{"field": "wilaya_code", "issue": "wilaya not loaded in database"}],
            )

        if payload.scenario_id is not None:
            scenario = self.scenario_repo.get_with_details(payload.scenario_id)
            if scenario is None:
                raise NotFoundError(
                    message=f"Scenario {payload.scenario_id} not found",
                    details=[{"field": "scenario_id", "issue": "scenario not found"}],
                )
            if wilaya_code is None:
                wilaya_code = scenario.primary_wilaya_code

        resolved_supply: float | None = payload.available_supply_mm3
        resolved_demands: dict[Sector, float] | None = (
            payload.demands_mm3.as_sector_dict() if payload.demands_mm3 is not None else None
        )

        if resolved_supply is None or resolved_demands is None:
            if scenario is not None:
                scen_sup, scen_dem, eff_start, eff_end = self._resolve_from_scenario(
                    scenario, p_start, p_end
                )
                if resolved_supply is None:
                    resolved_supply = scen_sup
                if resolved_demands is None:
                    resolved_demands = scen_dem
            elif wilaya_code is not None:
                w_sup, w_dem, eff_start, eff_end = self._resolve_from_wilaya(
                    wilaya_code, p_start, p_end
                )
                if resolved_supply is None:
                    resolved_supply = w_sup
                if resolved_demands is None:
                    resolved_demands = w_dem
            else:
                eff_start, eff_end = parse_year_month(format_year_month(date.today()))
        else:
            if p_start is not None and p_end is not None:
                eff_start, eff_end = p_start, p_end
            else:
                eff_start, eff_end = parse_year_month(format_year_month(date.today()))

        eff_from_str = format_year_month(eff_start)
        eff_to_str = format_year_month(eff_end)

        missing_fields: list[str] = []
        if resolved_supply is None:
            missing_fields.append("available_supply_mm3")
        if resolved_demands is None:
            missing_fields.append("demands_mm3")

        if missing_fields:
            return AllocationCompareResponse(
                allocation_run_id=None,
                wilaya_code=wilaya_code,
                scenario_id=payload.scenario_id,
                period_from=eff_from_str,
                period_to=eff_to_str,
                unit=CANONICAL_VOLUME_UNIT,
                available_supply_mm3=round(resolved_supply, 6) if resolved_supply is not None else None,
                demands_mm3=(
                    SectorBreakdown(**{s.value: resolved_demands[s] for s in Sector})
                    if resolved_demands is not None
                    else None
                ),
                missing_data=True,
                missing_fields=missing_fields,
                methods_compared=payload.methods,
                status_badges=[],
                results=[],
                created_at=None,
            )

        assert resolved_supply is not None and resolved_demands is not None

        priority_order = tuple(payload.priority_order) if payload.priority_order else DEFAULT_PRIORITY_ORDER
        alloc_input = AllocationInput(
            available_supply_mm3=resolved_supply,
            demands_mm3=resolved_demands,
            priority_order=priority_order,
            sector_weights=payload.sector_weights,
            min_delivered_mm3=payload.min_delivered_mm3,
            min_coverage_pct=payload.min_coverage_pct,
            equity_weight=payload.equity_weight,
        )
        try:
            method_results = compare_allocation_methods(alloc_input, methods=payload.methods)
        except ValueError as exc:
            raise ValidationError(
                message="Invalid allocation input",
                details=[{"field": "request", "issue": str(exc)}],
            ) from exc

        run = AllocationRun(
            wilaya_code=wilaya_code,
            scenario_id=payload.scenario_id,
            period_start=eff_start,
            period_end=eff_end,
            available_supply_mm3=round(resolved_supply, 6),
            methods_compared=",".join(m.value for m in payload.methods),
            status=DataStatus.SIMULATED.value,
        )
        self.allocation_repo.add(run)
        self.db.flush()

        orm_rows: list[AllocationResult] = []
        for res in method_results:
            constraints_json = json.dumps(res.binding_constraints)
            for sec in Sector:
                sec_out = res.sectors[sec]
                orm_rows.append(
                    AllocationResult(
                        allocation_run_id=run.id,
                        method=res.method.value,
                        sector=sec.value,
                        demand_mm3=sec_out.demand_mm3,
                        delivered_mm3=sec_out.delivered_mm3,
                        unmet_mm3=sec_out.unmet_mm3,
                        coverage_pct=sec_out.coverage_pct,
                        worst_served_coverage_pct=res.worst_served_coverage_pct,
                        binding_constraints=constraints_json,
                        supply_total_mm3=res.supply_total_mm3,
                        simulation_status=res.simulation_status,
                    )
                )
        self.allocation_repo.add_results(run, orm_rows)
        self.db.commit()

        badges = sorted({DataStatus.SIMULATED.value, *(r.simulation_status for r in method_results)})
        return AllocationCompareResponse(
            allocation_run_id=run.id,
            wilaya_code=run.wilaya_code,
            scenario_id=run.scenario_id,
            period_from=eff_from_str,
            period_to=eff_to_str,
            unit=CANONICAL_VOLUME_UNIT,
            available_supply_mm3=run.available_supply_mm3,
            demands_mm3=SectorBreakdown(**{s.value: round(resolved_demands[s], 6) for s in Sector}),
            missing_data=False,
            missing_fields=[],
            methods_compared=payload.methods,
            status_badges=badges,
            results=[self._to_comparison_item(r) for r in method_results],
            created_at=run.created_at,
        )

    def get_allocation_run(self, run_id: int) -> AllocationCompareResponse:
        """Retrieve a persisted AllocationRun and its method-level comparison results."""
        run = self.allocation_repo.get_with_results(run_id)
        if run is None:
            raise NotFoundError(
                message=f"AllocationRun {run_id} not found",
                details=[{"field": "id", "issue": "allocation run not found"}],
            )

        methods_order = [AllocationMethod(m) for m in run.methods_compared.split(",") if m]
        by_method: dict[str, list[AllocationResult]] = defaultdict(list)
        for row in run.results:
            by_method[row.method].append(row)

        items: list[AllocationMethodComparisonItem] = []
        demands_map: dict[str, float] = {s.value: 0.0 for s in Sector}
        statuses: set[str] = {run.status}

        for method_enum in methods_order:
            rows = by_method.get(method_enum.value, [])
            if not rows:
                continue
            first = rows[0]
            statuses.add(first.simulation_status)
            constraints: list[str] = []
            if first.binding_constraints:
                try:
                    parsed = json.loads(first.binding_constraints)
                    if isinstance(parsed, list):
                        constraints = [str(c) for c in parsed]
                except json.JSONDecodeError:
                    constraints = [first.binding_constraints]

            sec_items: dict[str, SectorAllocationItem] = {}
            for r in sorted(rows, key=lambda x: x.sector):
                sec_enum = Sector(r.sector)
                demands_map[sec_enum.value] = r.demand_mm3
                sec_items[sec_enum.value] = SectorAllocationItem(
                    sector=sec_enum,
                    demand_mm3=r.demand_mm3,
                    delivered_mm3=r.delivered_mm3,
                    unmet_mm3=r.unmet_mm3,
                    coverage_pct=r.coverage_pct,
                )

            total_dem = round(sum(s.demand_mm3 for s in sec_items.values()), 6)
            total_del = round(sum(s.delivered_mm3 for s in sec_items.values()), 6)
            total_unmet = round(max(0.0, total_dem - total_del), 6)
            items.append(
                AllocationMethodComparisonItem(
                    method=method_enum,
                    feasible=first.simulation_status != "INFEASIBLE",
                    supply_total_mm3=first.supply_total_mm3,
                    total_demand_mm3=total_dem,
                    total_delivered_mm3=total_del,
                    total_unmet_mm3=total_unmet,
                    worst_served_coverage_pct=first.worst_served_coverage_pct,
                    binding_constraints=constraints,
                    simulation_status=first.simulation_status,
                    sectors=sec_items,
                )
            )

        return AllocationCompareResponse(
            allocation_run_id=run.id,
            wilaya_code=run.wilaya_code,
            scenario_id=run.scenario_id,
            period_from=format_year_month(run.period_start),
            period_to=format_year_month(run.period_end),
            unit=CANONICAL_VOLUME_UNIT,
            available_supply_mm3=run.available_supply_mm3,
            demands_mm3=SectorBreakdown(**demands_map),
            missing_data=False,
            missing_fields=[],
            methods_compared=methods_order,
            status_badges=sorted(statuses),
            results=items,
            created_at=run.created_at,
        )

    @staticmethod
    def _to_comparison_item(res: AllocationMethodResult) -> AllocationMethodComparisonItem:
        sectors_out = {
            sec.value: SectorAllocationItem(
                sector=sec,
                demand_mm3=out.demand_mm3,
                delivered_mm3=out.delivered_mm3,
                unmet_mm3=out.unmet_mm3,
                coverage_pct=out.coverage_pct,
            )
            for sec, out in res.sectors.items()
        }
        return AllocationMethodComparisonItem(
            method=res.method,
            feasible=res.feasible,
            supply_total_mm3=res.supply_total_mm3,
            total_demand_mm3=res.total_demand_mm3,
            total_delivered_mm3=res.total_delivered_mm3,
            total_unmet_mm3=res.total_unmet_mm3,
            worst_served_coverage_pct=res.worst_served_coverage_pct,
            binding_constraints=list(res.binding_constraints),
            simulation_status=res.simulation_status,
            sectors=sectors_out,
        )
