"""Scenario creation, execution, and retrieval orchestration service."""

from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.accounting.balance import compute_coverage_percentage, estimate_depletion_window_months
from app.core.constants import (
    CANONICAL_VOLUME_UNIT,
    VALID_WILAYA_CODES,
    DataQuality,
    DataStatus,
    InflowCase,
    Sector,
)
from app.core.errors import NotFoundError, ValidationError
from app.core.periods import format_year_month, iter_months, parse_year_month
from app.persistence.models import (
    Observation,
    Scenario,
    ScenarioInput,
    ScenarioResult,
    SectorDemand,
    Transfer,
)
from app.persistence.repositories import ResourceRepository, ScenarioRepository
from app.resources.domain import compute_served_volume
from app.resources.service import latest_links_per_asset
from app.schemas.scenarios import (
    DepletionWindowSummary,
    ScenarioBalanceSummary,
    ScenarioCreateRequest,
    ScenarioMonthlyPoint,
    ScenarioProvenance,
    ScenarioResponse,
    ScenarioRunOutput,
    SectorEffect,
    ShortageSummary,
    StorageRangeSummary,
)
from app.simulation.engine import (
    MonthlyBaselineSeriesPoint,
    ScenarioSimulationConfig,
    run_pure_simulation,
)


def _parse_period_or_raise(raw: str, field_name: str) -> tuple[date, date]:
    try:
        return parse_year_month(raw)
    except ValueError as exc:
        raise ValidationError(
            message="Invalid scenario period",
            details=[{"field": field_name, "issue": str(exc)}],
        ) from exc


class ScenarioService:
    """Service orchestrating scenario creation, execution, and persistence."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.scenario_repo = ScenarioRepository(db)
        self.resource_repo = ResourceRepository(db)

    def create_scenario(self, payload: ScenarioCreateRequest) -> ScenarioResponse:
        """Validate and persist a new Scenario and its normalized ScenarioInput rows."""
        start_bounds = _parse_period_or_raise(payload.period_from, "period_from")
        end_bounds = _parse_period_or_raise(payload.period_to, "period_to")
        if end_bounds[1] < start_bounds[0]:
            raise ValidationError(
                message="Invalid scenario period range",
                details=[{"field": "period_to", "issue": "must be >= period_from"}],
            )

        if payload.dataset_file_id is not None:
            if self.scenario_repo.get_dataset_file(payload.dataset_file_id) is None:
                raise NotFoundError(
                    message=f"DatasetFile {payload.dataset_file_id} not found",
                    details=[{"field": "dataset_file_id", "issue": "dataset not found"}],
                )

        if payload.ai_inference_id is not None:
            inference = self.scenario_repo.get_model_inference(payload.ai_inference_id)
            if inference is None:
                raise NotFoundError(
                    message=f"ModelInference {payload.ai_inference_id} not found",
                    details=[{"field": "ai_inference_id", "issue": "inference not found"}],
                )
            if inference.predicted_value is not None and inference.target_variable != "inflow":
                raise ValidationError(
                    message="Only 'inflow' inferences can feed a scenario",
                    details=[
                        {
                            "field": "ai_inference_id",
                            "issue": f"target_variable is '{inference.target_variable}', expected 'inflow'",
                        }
                    ],
                )

        dedup_wilayas = list(dict.fromkeys(payload.wilaya_codes))
        primary_code = dedup_wilayas[0] if dedup_wilayas else None

        scenario = Scenario(
            name=payload.name,
            description=payload.description,
            scope_type=payload.scope_type,
            primary_wilaya_code=primary_code,
            period_start=start_bounds[0],
            period_end=end_bounds[1],
            inflow_case=payload.inflow_case.value,
            loss_fraction=payload.loss_fraction,
            extra_supply_mm3=payload.extra_supply_mm3,
            supply_cut_mm3=payload.supply_cut_mm3,
            dataset_file_id=payload.dataset_file_id,
            run_status="CREATED",
        )
        self.scenario_repo.add(scenario)
        self.db.flush()

        for w_code in dedup_wilayas:
            self.scenario_repo.add_input(
                ScenarioInput(
                    scenario_id=scenario.id,
                    wilaya_code=w_code,
                    parameter_type="scope_wilaya",
                )
            )

        for sector, pct in payload.sector_demand_pct_changes.items():
            self.scenario_repo.add_input(
                ScenarioInput(
                    scenario_id=scenario.id,
                    parameter_type="sector_demand_pct_change",
                    sector=sector.value,
                    numeric_value=pct,
                )
            )

        if payload.ai_inference_id is not None:
            self.scenario_repo.add_input(
                ScenarioInput(
                    scenario_id=scenario.id,
                    parameter_type="ai_inference",
                    model_inference_id=payload.ai_inference_id,
                )
            )

        self.db.commit()
        return self.get_scenario(scenario.id)

    def _resolve_scope_wilayas(self, scenario: Scenario) -> list[str]:
        if scenario.scope_type == "national":
            return list(VALID_WILAYA_CODES)
        scoped = [
            inp.wilaya_code
            for inp in scenario.inputs
            if inp.parameter_type == "scope_wilaya" and inp.wilaya_code is not None
        ]
        if scoped:
            return list(dict.fromkeys(scoped))
        if scenario.primary_wilaya_code is not None:
            return [scenario.primary_wilaya_code]
        return []

    def _resolve_sector_pct_changes(self, scenario: Scenario) -> dict[str, float]:
        changes: dict[str, float] = {}
        for inp in scenario.inputs:
            if inp.parameter_type == "sector_demand_pct_change" and inp.sector and inp.numeric_value is not None:
                changes[inp.sector] = inp.numeric_value
        return changes

    def _resolve_ai_inference_id(self, scenario: Scenario) -> int | None:
        for inp in scenario.inputs:
            if inp.parameter_type == "ai_inference" and inp.model_inference_id is not None:
                return inp.model_inference_id
        return None

    def _build_baseline_inputs(
        self,
        scenario: Scenario,
        scope_wilayas: list[str],
    ) -> tuple[
        list[MonthlyBaselineSeriesPoint],
        float | None,
        float | None,
        float,
        set[int],
        set[str],
        list[str],
        list[str],
    ]:
        scope_set = set(scope_wilayas)
        months = iter_months(scenario.period_start, scenario.period_end)

        # Assets serving or hosted in scope (unique assets only)
        all_assets = self.resource_repo.list_assets()
        active_links = latest_links_per_asset(self.resource_repo.list_service_links())

        # Map asset_id -> total service share serving scope_set (capped <= 1.0 by invariant)
        asset_scope_share: dict[int, float] = defaultdict(float)
        for lnk in active_links:
            if lnk.wilaya_code in scope_set:
                asset_scope_share[lnk.asset_id] += lnk.service_share

        hosted_in_scope = [a for a in all_assets if a.host_wilaya_code in scope_set]
        served_asset_ids = set(asset_scope_share.keys())

        # Initial storage and capacity counted once at host wilaya!
        stor_caps = [
            a.reservoir.total_capacity_mm3
            for a in hosted_in_scope
            if a.reservoir is not None
        ]
        dead_stors = [
            a.reservoir.dead_storage_mm3
            for a in hosted_in_scope
            if a.reservoir is not None
        ]
        init_stors = [
            a.reservoir.initial_storage_mm3
            for a in hosted_in_scope
            if a.reservoir is not None and a.reservoir.initial_storage_mm3 is not None
        ]
        storage_capacity = round(sum(stor_caps), 6) if stor_caps else None
        dead_storage = round(sum(dead_stors), 6) if dead_stors else 0.0
        initial_storage = round(sum(init_stors), 6) if init_stors else None

        # Observations filtered by optional dataset_file_id if selected, else all available
        obs_rows = self.resource_repo.list_observations(
            period_from=scenario.period_start,
            period_to=scenario.period_end,
            dataset_file_id=scenario.dataset_file_id,
        )
        # Fallback if selected dataset only contains demand rows (no observations)
        if scenario.dataset_file_id is not None and not obs_rows:
            obs_rows = self.resource_repo.list_observations(
                period_from=scenario.period_start,
                period_to=scenario.period_end,
            )

        obs_by_month_asset: dict[tuple[date, int, str], Observation] = {}
        source_ids: set[int] = set()
        statuses: set[str] = set()
        for obs in obs_rows:
            if obs.asset_id in served_asset_ids or any(a.id == obs.asset_id for a in hosted_in_scope):
                obs_by_month_asset[(obs.period_start, obs.asset_id, obs.variable)] = obs
                source_ids.add(obs.source_id)
                statuses.add(obs.status)

        # Transfers crossing the scope boundary (subtracted from out, added to in once)
        transfers: list[Transfer] = self.resource_repo.list_transfers()
        transfers_by_month: dict[date, float] = defaultdict(float)
        for tr in transfers:
            if tr.period_start < scenario.period_start or tr.period_start > scenario.period_end:
                continue
            in_scope_from = tr.from_wilaya_code in scope_set
            in_scope_to = tr.to_wilaya_code in scope_set
            if in_scope_to and not in_scope_from:
                transfers_by_month[tr.period_start] += tr.volume_mm3 * (1.0 - tr.loss_fraction)
                source_ids.add(tr.source_id)
            elif in_scope_from and not in_scope_to:
                transfers_by_month[tr.period_start] -= tr.volume_mm3
                source_ids.add(tr.source_id)

        # Demands in scope
        demand_rows: list[SectorDemand] = self.resource_repo.list_demands(
            period_from=scenario.period_start,
            period_to=scenario.period_end,
            dataset_file_id=scenario.dataset_file_id,
        )
        if scenario.dataset_file_id is not None and not demand_rows:
            demand_rows = self.resource_repo.list_demands(
                period_from=scenario.period_start,
                period_to=scenario.period_end,
            )

        demand_by_month: dict[date, dict[str, float]] = defaultdict(lambda: {s.value: 0.0 for s in Sector})
        wilayas_with_demand: set[str] = set()
        for row in demand_rows:
            if row.wilaya_code in scope_set:
                demand_by_month[row.period_start][row.sector] = round(
                    demand_by_month[row.period_start][row.sector] + row.value, 6
                )
                wilayas_with_demand.add(row.wilaya_code)
                source_ids.add(row.source_id)
                statuses.add(row.status)

        # Build monthly points preserving missing data (None when no supply or no demand exists)
        series: list[MonthlyBaselineSeriesPoint] = []
        for m_start, m_end in months:
            supply_parts: list[float] = []
            for asset_id, share in asset_scope_share.items():
                prod_obs = obs_by_month_asset.get((m_start, asset_id, "production"))
                rel_obs = obs_by_month_asset.get((m_start, asset_id, "release"))
                inflow_obs = obs_by_month_asset.get((m_start, asset_id, "inflow"))
                chosen_obs = prod_obs or inflow_obs or rel_obs
                if chosen_obs is not None:
                    vol = compute_served_volume(chosen_obs.value, share)
                    if vol is not None:
                        supply_parts.append(vol)

            month_supply = round(sum(supply_parts), 6) if supply_parts else None
            month_demand = demand_by_month[m_start] if m_start in demand_by_month else None

            evap = 0.0
            for a in hosted_in_scope:
                if a.reservoir and a.reservoir.evaporation_rate_monthly and initial_storage:
                    stor_obs = obs_by_month_asset.get((m_start, a.id, "storage"))
                    base_s = stor_obs.value if stor_obs else (a.reservoir.initial_storage_mm3 or 0.0)
                    evap += base_s * a.reservoir.evaporation_rate_monthly

            series.append(
                MonthlyBaselineSeriesPoint(
                    period_start=m_start,
                    period_end=m_end,
                    baseline_supply_mm3=month_supply,
                    demand_by_sector_mm3=month_demand,
                    evaporation_mm3=round(evap, 6),
                    net_transfer_mm3=round(transfers_by_month.get(m_start, 0.0), 6),
                )
            )

        wilayas_covered = sorted(
            w for w in scope_wilayas if w in wilayas_with_demand or any(a.host_wilaya_code == w for a in hosted_in_scope)
        )
        wilayas_missing = sorted(w for w in scope_wilayas if w not in set(wilayas_covered))
        if not statuses:
            statuses.add(DataStatus.SIMULATED.value)

        return (
            series,
            initial_storage,
            storage_capacity,
            dead_storage,
            source_ids,
            statuses,
            wilayas_covered,
            wilayas_missing,
        )

    def run_scenario(self, scenario_id: int) -> ScenarioResponse:
        """Execute a persisted Scenario and store its ScenarioResult rows."""
        scenario = self.scenario_repo.get_with_details(scenario_id)
        if scenario is None:
            raise NotFoundError(
                message=f"Scenario {scenario_id} not found",
                details=[{"field": "id", "issue": "scenario not found"}],
            )

        scope_wilayas = self._resolve_scope_wilayas(scenario)
        pct_changes = self._resolve_sector_pct_changes(scenario)
        ai_inf_id = self._resolve_ai_inference_id(scenario)

        ai_delta = 0.0
        if ai_inf_id is not None:
            inf = self.scenario_repo.get_model_inference(ai_inf_id)
            if inf is not None and inf.predicted_value is not None and inf.target_variable == "inflow":
                # AI output can optionally enter scenario as an exogenous delta input only
                ai_delta = inf.predicted_value

        (
            series,
            initial_storage,
            storage_capacity,
            dead_storage,
            source_ids,
            statuses,
            wilayas_covered,
            wilayas_missing,
        ) = self._build_baseline_inputs(scenario, scope_wilayas)

        sim_summary = run_pure_simulation(
            series,
            ScenarioSimulationConfig(
                inflow_case=InflowCase(scenario.inflow_case),
                sector_pct_changes=pct_changes,
                loss_fraction=scenario.loss_fraction,
                extra_supply_mm3=scenario.extra_supply_mm3,
                supply_cut_mm3=scenario.supply_cut_mm3,
                initial_storage_mm3=initial_storage,
                storage_capacity_mm3=storage_capacity,
                dead_storage_mm3=dead_storage,
                ai_inflow_delta_mm3=ai_delta,
            ),
        )

        provenance_note = (
            f"sources={sorted(source_ids)}; covered={len(wilayas_covered)}; "
            f"missing={len(wilayas_missing)}"
        )
        orm_results: list[ScenarioResult] = []
        primary_wilaya = scope_wilayas[0] if len(scope_wilayas) == 1 else None
        for pt in sim_summary.monthly_points:
            orm_results.append(
                ScenarioResult(
                    scenario_id=scenario.id,
                    wilaya_code=primary_wilaya,
                    period_start=pt.period_start,
                    period_end=pt.period_end,
                    baseline_supply_mm3=pt.baseline_supply_mm3,
                    baseline_demand_mm3=pt.baseline_demand_mm3,
                    baseline_storage_mm3=pt.baseline_storage_mm3,
                    scenario_supply_mm3=pt.scenario_supply_mm3,
                    scenario_demand_mm3=pt.scenario_demand_mm3,
                    scenario_storage_mm3=pt.scenario_storage_mm3,
                    storage_low_mm3=pt.storage_low_mm3,
                    storage_central_mm3=pt.storage_central_mm3,
                    storage_high_mm3=pt.storage_high_mm3,
                    shortage_mm3=pt.shortage_mm3,
                    coverage_pct=pt.coverage_pct,
                    industry_demand_mm3=pt.industry_demand_mm3,
                    services_demand_mm3=pt.services_demand_mm3,
                    agriculture_demand_mm3=pt.agriculture_demand_mm3,
                    depletion_window_months=sim_summary.depletion_window_months,
                    status=DataStatus.SIMULATED.value,
                    quality=DataQuality.MEDIUM.value,
                    provenance_note=provenance_note,
                )
            )

        self.scenario_repo.replace_results(scenario, orm_results)
        scenario.run_status = "COMPLETED"
        self.db.commit()

        return self.get_scenario(
            scenario.id,
            _run_cache=(sim_summary, sorted(source_ids), sorted(statuses), wilayas_covered, wilayas_missing),
        )

    def get_scenario(
        self,
        scenario_id: int,
        _run_cache: tuple[object, list[int], list[str], list[str], list[str]] | None = None,
    ) -> ScenarioResponse:
        """Return Scenario metadata and results if executed."""
        scenario = self.scenario_repo.get_with_details(scenario_id)
        if scenario is None:
            raise NotFoundError(
                message=f"Scenario {scenario_id} not found",
                details=[{"field": "id", "issue": "scenario not found"}],
            )

        scope_wilayas = self._resolve_scope_wilayas(scenario)
        pct_changes = self._resolve_sector_pct_changes(scenario)
        ai_inf_id = self._resolve_ai_inference_id(scenario)

        run_output: ScenarioRunOutput | None = None
        if scenario.run_status == "COMPLETED" and scenario.results:
            ordered_rows = sorted(scenario.results, key=lambda r: r.period_start)
            if _run_cache is not None:
                sim_summary, source_ids, badges, wilayas_covered, wilayas_missing = _run_cache
                # sim_summary is SimulationSummary
                baseline_sec = sim_summary.baseline_sector_totals_mm3  # type: ignore[attr-defined]
                scenario_sec = sim_summary.scenario_sector_totals_mm3  # type: ignore[attr-defined]
                base_short = sim_summary.baseline_total_shortage_mm3  # type: ignore[attr-defined]
                scen_short = sim_summary.scenario_total_shortage_mm3  # type: ignore[attr-defined]
                base_sup = sim_summary.baseline_total_supply_mm3  # type: ignore[attr-defined]
                base_dem = sim_summary.baseline_total_demand_mm3  # type: ignore[attr-defined]
                base_cov = sim_summary.baseline_coverage_pct  # type: ignore[attr-defined]
                base_end = sim_summary.baseline_end_storage_mm3  # type: ignore[attr-defined]
                scen_sup = sim_summary.scenario_total_supply_mm3  # type: ignore[attr-defined]
                scen_dem = sim_summary.scenario_total_demand_mm3  # type: ignore[attr-defined]
                scen_cov = sim_summary.scenario_coverage_pct  # type: ignore[attr-defined]
                scen_end = sim_summary.scenario_end_storage_mm3  # type: ignore[attr-defined]
                low_end = sim_summary.storage_low_end_mm3  # type: ignore[attr-defined]
                cen_end = sim_summary.storage_central_end_mm3  # type: ignore[attr-defined]
                high_end = sim_summary.storage_high_end_mm3  # type: ignore[attr-defined]
                depletion_months = sim_summary.depletion_window_months  # type: ignore[attr-defined]
            else:
                # Reconstruct cleanly from persisted ScenarioResult rows on GET
                source_ids = []
                badges = sorted({r.status for r in ordered_rows})
                wilayas_covered = scope_wilayas
                wilayas_missing = []
                base_sup_l = [r.baseline_supply_mm3 for r in ordered_rows if r.baseline_supply_mm3 is not None]
                base_dem_l = [r.baseline_demand_mm3 for r in ordered_rows if r.baseline_demand_mm3 is not None]
                scen_sup_l = [r.scenario_supply_mm3 for r in ordered_rows if r.scenario_supply_mm3 is not None]
                scen_dem_l = [r.scenario_demand_mm3 for r in ordered_rows if r.scenario_demand_mm3 is not None]
                scen_sho_l = [r.shortage_mm3 for r in ordered_rows if r.shortage_mm3 is not None]

                base_sup = round(sum(base_sup_l), 6) if base_sup_l else None
                base_dem = round(sum(base_dem_l), 6) if base_dem_l else None
                scen_sup = round(sum(scen_sup_l), 6) if scen_sup_l else None
                scen_dem = round(sum(scen_dem_l), 6) if scen_dem_l else None
                scen_short = round(sum(scen_sho_l), 6) if scen_sho_l else None

                base_short_parts = [
                    max(0.0, r.baseline_demand_mm3 - min(r.baseline_supply_mm3, r.baseline_demand_mm3))
                    for r in ordered_rows
                    if r.baseline_demand_mm3 is not None and r.baseline_supply_mm3 is not None
                ]
                base_short = round(sum(base_short_parts), 6) if base_short_parts else None
                base_end = ordered_rows[-1].baseline_storage_mm3
                scen_end = ordered_rows[-1].scenario_storage_mm3
                low_end = ordered_rows[-1].storage_low_mm3
                cen_end = ordered_rows[-1].storage_central_mm3
                high_end = ordered_rows[-1].storage_high_mm3
                base_cov = (
                    compute_coverage_percentage(max(0.0, base_dem - (base_short or 0.0)), base_dem)
                    if base_dem is not None and base_short is not None
                    else None
                )
                scen_cov = (
                    compute_coverage_percentage(max(0.0, scen_dem - (scen_short or 0.0)), scen_dem)
                    if scen_dem is not None and scen_short is not None
                    else None
                )
                depletion_months = ordered_rows[-1].depletion_window_months
                if depletion_months is None:
                    depletion_months = estimate_depletion_window_months(
                        ordered_rows[0].scenario_storage_mm3,
                        [r.scenario_storage_mm3 for r in ordered_rows],
                    )

                ind_vals = [r.industry_demand_mm3 for r in ordered_rows if r.industry_demand_mm3 is not None]
                srv_vals = [r.services_demand_mm3 for r in ordered_rows if r.services_demand_mm3 is not None]
                agr_vals = [r.agriculture_demand_mm3 for r in ordered_rows if r.agriculture_demand_mm3 is not None]
                scenario_sec = (
                    {
                        Sector.INDUSTRY.value: round(sum(ind_vals), 6),
                        Sector.SERVICES.value: round(sum(srv_vals), 6),
                        Sector.AGRICULTURE.value: round(sum(agr_vals), 6),
                    }
                    if ind_vals or srv_vals or agr_vals
                    else None
                )
                baseline_sec = (
                    {
                        s: round(scenario_sec[s] / (1.0 + pct_changes.get(s, 0.0) / 100.0), 6)
                        if (1.0 + pct_changes.get(s, 0.0) / 100.0) > 0
                        else 0.0
                        for s in (Sector.INDUSTRY.value, Sector.SERVICES.value, Sector.AGRICULTURE.value)
                    }
                    if scenario_sec is not None
                    else None
                )

            sector_effects: dict[str, SectorEffect] = {}
            if baseline_sec is not None and scenario_sec is not None:
                for sec_name in (Sector.INDUSTRY.value, Sector.SERVICES.value, Sector.AGRICULTURE.value):
                    b_val = baseline_sec.get(sec_name, 0.0)
                    s_val = scenario_sec.get(sec_name, 0.0)
                    sector_effects[sec_name] = SectorEffect(
                        baseline_mm3=b_val,
                        scenario_mm3=s_val,
                        delta_mm3=round(s_val - b_val, 6),
                        pct_change=pct_changes.get(sec_name, 0.0),
                    )

            delta_short = (
                round(scen_short - base_short, 6)
                if scen_short is not None and base_short is not None
                else None
            )

            run_output = ScenarioRunOutput(
                unit=CANONICAL_VOLUME_UNIT,
                baseline=ScenarioBalanceSummary(
                    total_supply_mm3=base_sup,
                    total_demand_mm3=base_dem,
                    total_shortage_mm3=base_short,
                    end_storage_mm3=base_end,
                    coverage_pct=base_cov,
                ),
                scenario=ScenarioBalanceSummary(
                    total_supply_mm3=scen_sup,
                    total_demand_mm3=scen_dem,
                    total_shortage_mm3=scen_short,
                    end_storage_mm3=scen_end,
                    coverage_pct=scen_cov,
                ),
                storage_range=StorageRangeSummary(
                    low_end_mm3=low_end,
                    central_end_mm3=cen_end,
                    high_end_mm3=high_end,
                ),
                shortage=ShortageSummary(
                    total_shortage_mm3=scen_short,
                    baseline_shortage_mm3=base_short,
                    delta_shortage_mm3=delta_short,
                ),
                sector_effects=sector_effects,
                depletion_window=DepletionWindowSummary(
                    months=depletion_months,
                    calculable=depletion_months is not None,
                ),
                data_provenance=ScenarioProvenance(
                    source_ids=source_ids,
                    dataset_file_id=scenario.dataset_file_id,
                    ai_inference_id=ai_inf_id,
                    wilayas_covered=wilayas_covered,
                    wilayas_missing_data=wilayas_missing,
                    note=ordered_rows[-1].provenance_note,
                ),
                status_badges=badges,
                monthly=[
                    ScenarioMonthlyPoint(
                        period=format_year_month(r.period_start),
                        period_start=r.period_start,
                        period_end=r.period_end,
                        baseline_supply_mm3=r.baseline_supply_mm3,
                        baseline_demand_mm3=r.baseline_demand_mm3,
                        baseline_storage_mm3=r.baseline_storage_mm3,
                        scenario_supply_mm3=r.scenario_supply_mm3,
                        scenario_demand_mm3=r.scenario_demand_mm3,
                        scenario_storage_mm3=r.scenario_storage_mm3,
                        storage_low_mm3=r.storage_low_mm3,
                        storage_central_mm3=r.storage_central_mm3,
                        storage_high_mm3=r.storage_high_mm3,
                        shortage_mm3=r.shortage_mm3,
                        coverage_pct=r.coverage_pct,
                        industry_demand_mm3=r.industry_demand_mm3,
                        services_demand_mm3=r.services_demand_mm3,
                        agriculture_demand_mm3=r.agriculture_demand_mm3,
                    )
                    for r in ordered_rows
                ],
            )

        return ScenarioResponse(
            id=scenario.id,
            name=scenario.name,
            description=scenario.description,
            scope_type=scenario.scope_type,
            scope_wilayas=scope_wilayas,
            period_from=format_year_month(scenario.period_start),
            period_to=format_year_month(scenario.period_end),
            inflow_case=InflowCase(scenario.inflow_case),
            sector_demand_pct_changes=pct_changes,
            loss_fraction=scenario.loss_fraction,
            extra_supply_mm3=scenario.extra_supply_mm3,
            supply_cut_mm3=scenario.supply_cut_mm3,
            dataset_file_id=scenario.dataset_file_id,
            ai_inference_id=ai_inf_id,
            run_status=scenario.run_status,
            created_at=scenario.created_at,
            updated_at=scenario.updated_at,
            results=run_output,
        )
