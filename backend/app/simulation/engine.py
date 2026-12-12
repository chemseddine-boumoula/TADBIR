"""Pure scenario simulation engine built atop pure accounting and demand functions."""

from dataclasses import dataclass
from datetime import date

from app.accounting.balance import (
    MonthlyBalanceInput,
    apply_inflow_case,
    compute_coverage_percentage,
    compute_monthly_water_balance,
    estimate_depletion_window_months,
)
from app.core.constants import InflowCase, Sector
from app.core.periods import format_year_month
from app.demand.domain import apply_sector_pct_changes


@dataclass(frozen=True, slots=True)
class MonthlyBaselineSeriesPoint:
    """Pure monthly baseline data aggregated over the selected scope."""

    period_start: date
    period_end: date
    baseline_supply_mm3: float | None
    demand_by_sector_mm3: dict[str, float] | None
    evaporation_mm3: float = 0.0
    net_transfer_mm3: float = 0.0


@dataclass(frozen=True, slots=True)
class ScenarioSimulationConfig:
    """Pure scenario configuration parameters."""

    inflow_case: InflowCase
    sector_pct_changes: dict[str, float]
    loss_fraction: float
    extra_supply_mm3: float = 0.0
    supply_cut_mm3: float = 0.0
    initial_storage_mm3: float | None = None
    storage_capacity_mm3: float | None = None
    dead_storage_mm3: float = 0.0
    baseline_loss_fraction: float = 0.15
    ai_inflow_delta_mm3: float = 0.0


@dataclass(frozen=True, slots=True)
class MonthlySimulationPoint:
    """Simulated monthly comparison between baseline and scenario."""

    period: str
    period_start: date
    period_end: date
    baseline_supply_mm3: float | None
    baseline_demand_mm3: float | None
    baseline_storage_mm3: float | None
    baseline_shortage_mm3: float | None
    baseline_coverage_pct: float | None
    scenario_supply_mm3: float | None
    scenario_demand_mm3: float | None
    scenario_storage_mm3: float | None
    storage_low_mm3: float | None
    storage_central_mm3: float | None
    storage_high_mm3: float | None
    shortage_mm3: float | None
    coverage_pct: float | None
    industry_demand_mm3: float | None
    services_demand_mm3: float | None
    agriculture_demand_mm3: float | None


@dataclass(frozen=True, slots=True)
class SimulationSummary:
    """Aggregated summary across all simulated months."""

    monthly_points: list[MonthlySimulationPoint]
    baseline_total_supply_mm3: float | None
    baseline_total_demand_mm3: float | None
    baseline_total_shortage_mm3: float | None
    baseline_end_storage_mm3: float | None
    baseline_coverage_pct: float | None
    scenario_total_supply_mm3: float | None
    scenario_total_demand_mm3: float | None
    scenario_total_shortage_mm3: float | None
    scenario_end_storage_mm3: float | None
    scenario_coverage_pct: float | None
    storage_low_end_mm3: float | None
    storage_central_end_mm3: float | None
    storage_high_end_mm3: float | None
    baseline_sector_totals_mm3: dict[str, float] | None
    scenario_sector_totals_mm3: dict[str, float] | None
    depletion_window_months: int | None


def run_pure_simulation(
    baseline_series: list[MonthlyBaselineSeriesPoint],
    config: ScenarioSimulationConfig,
) -> SimulationSummary:
    """Run deterministic monthly baseline vs. scenario simulation with low/central/high ranges."""
    base_stor = config.initial_storage_mm3
    scen_stor_selected = config.initial_storage_mm3
    stor_low = config.initial_storage_mm3
    stor_central = config.initial_storage_mm3
    stor_high = config.initial_storage_mm3

    points: list[MonthlySimulationPoint] = []
    selected_storage_traj: list[float | None] = []

    base_sup_vals: list[float] = []
    base_dem_vals: list[float] = []
    base_sho_vals: list[float] = []
    base_del_vals: list[float] = []

    scen_sup_vals: list[float] = []
    scen_dem_vals: list[float] = []
    scen_sho_vals: list[float] = []
    scen_del_vals: list[float] = []

    base_sec_accum = {s.value: 0.0 for s in Sector}
    scen_sec_accum = {s.value: 0.0 for s in Sector}
    any_demand = False

    for step in baseline_series:
        base_demand_total = (
            round(sum(step.demand_by_sector_mm3.values()), 6)
            if step.demand_by_sector_mm3 is not None
            else None
        )
        scen_sectors = apply_sector_pct_changes(step.demand_by_sector_mm3, config.sector_pct_changes)
        scen_demand_total = (
            round(sum(scen_sectors.values()), 6)
            if scen_sectors is not None
            else None
        )

        if step.demand_by_sector_mm3 is not None and scen_sectors is not None:
            any_demand = True
            for s in Sector:
                base_sec_accum[s.value] = round(
                    base_sec_accum[s.value] + step.demand_by_sector_mm3.get(s.value, 0.0), 6
                )
                scen_sec_accum[s.value] = round(
                    scen_sec_accum[s.value] + scen_sectors.get(s.value, 0.0), 6
                )

        # Baseline step (central inflow, baseline loss fraction, no intervention)
        base_out = compute_monthly_water_balance(
            MonthlyBalanceInput(
                gross_supply_mm3=step.baseline_supply_mm3,
                demand_mm3=base_demand_total,
                initial_storage_mm3=base_stor,
                storage_capacity_mm3=config.storage_capacity_mm3,
                dead_storage_mm3=config.dead_storage_mm3,
                net_transfer_mm3=step.net_transfer_mm3,
                loss_fraction=config.baseline_loss_fraction,
                evaporation_mm3=step.evaporation_mm3,
            )
        )
        base_stor = base_out.end_storage_mm3

        # Helper to run one inflow case for scenario parameters
        def _run_case(case: InflowCase, cur_stor: float | None) -> tuple[float | None, float | None, float | None, float | None, float | None]:
            scaled_supply = apply_inflow_case(step.baseline_supply_mm3, case)
            if scaled_supply is not None:
                scaled_supply = max(0.0, scaled_supply + config.ai_inflow_delta_mm3)
            out = compute_monthly_water_balance(
                MonthlyBalanceInput(
                    gross_supply_mm3=scaled_supply,
                    demand_mm3=scen_demand_total,
                    initial_storage_mm3=cur_stor,
                    storage_capacity_mm3=config.storage_capacity_mm3,
                    dead_storage_mm3=config.dead_storage_mm3,
                    net_transfer_mm3=step.net_transfer_mm3,
                    loss_fraction=config.loss_fraction,
                    evaporation_mm3=step.evaporation_mm3,
                    extra_supply_mm3=config.extra_supply_mm3,
                    supply_cut_mm3=config.supply_cut_mm3,
                )
            )
            return (
                out.net_supply_after_loss_mm3,
                out.delivered_mm3,
                out.shortage_mm3,
                out.coverage_pct,
                out.end_storage_mm3,
            )

        low_res = _run_case(InflowCase.LOW, stor_low)
        cen_res = _run_case(InflowCase.CENTRAL, stor_central)
        high_res = _run_case(InflowCase.HIGH, stor_high)
        stor_low = low_res[4]
        stor_central = cen_res[4]
        stor_high = high_res[4]

        if config.inflow_case == InflowCase.LOW:
            sel_sup, sel_del, sel_sho, sel_cov, stor_sel = low_res
        elif config.inflow_case == InflowCase.HIGH:
            sel_sup, sel_del, sel_sho, sel_cov, stor_sel = high_res
        else:
            sel_sup, sel_del, sel_sho, sel_cov, stor_sel = cen_res
        scen_stor_selected = stor_sel
        selected_storage_traj.append(scen_stor_selected)

        if base_out.net_supply_after_loss_mm3 is not None:
            base_sup_vals.append(base_out.net_supply_after_loss_mm3)
        if base_demand_total is not None:
            base_dem_vals.append(base_demand_total)
        if base_out.shortage_mm3 is not None:
            base_sho_vals.append(base_out.shortage_mm3)
        if base_out.delivered_mm3 is not None:
            base_del_vals.append(base_out.delivered_mm3)

        if sel_sup is not None:
            scen_sup_vals.append(sel_sup)
        if scen_demand_total is not None:
            scen_dem_vals.append(scen_demand_total)
        if sel_sho is not None:
            scen_sho_vals.append(sel_sho)
        if sel_del is not None:
            scen_del_vals.append(sel_del)

        points.append(
            MonthlySimulationPoint(
                period=format_year_month(step.period_start),
                period_start=step.period_start,
                period_end=step.period_end,
                baseline_supply_mm3=base_out.net_supply_after_loss_mm3,
                baseline_demand_mm3=base_demand_total,
                baseline_storage_mm3=base_out.end_storage_mm3,
                baseline_shortage_mm3=base_out.shortage_mm3,
                baseline_coverage_pct=base_out.coverage_pct,
                scenario_supply_mm3=sel_sup,
                scenario_demand_mm3=scen_demand_total,
                scenario_storage_mm3=scen_stor_selected,
                storage_low_mm3=stor_low,
                storage_central_mm3=stor_central,
                storage_high_mm3=stor_high,
                shortage_mm3=sel_sho,
                coverage_pct=sel_cov,
                industry_demand_mm3=scen_sectors[Sector.INDUSTRY.value] if scen_sectors else None,
                services_demand_mm3=scen_sectors[Sector.SERVICES.value] if scen_sectors else None,
                agriculture_demand_mm3=scen_sectors[Sector.AGRICULTURE.value] if scen_sectors else None,
            )
        )

    base_total_dem = round(sum(base_dem_vals), 6) if base_dem_vals else None
    base_total_del = round(sum(base_del_vals), 6) if base_del_vals else None
    scen_total_dem = round(sum(scen_dem_vals), 6) if scen_dem_vals else None
    scen_total_del = round(sum(scen_del_vals), 6) if scen_del_vals else None

    depletion_window = estimate_depletion_window_months(
        config.initial_storage_mm3,
        selected_storage_traj,
        dead_storage_mm3=config.dead_storage_mm3,
    )

    return SimulationSummary(
        monthly_points=points,
        baseline_total_supply_mm3=round(sum(base_sup_vals), 6) if base_sup_vals else None,
        baseline_total_demand_mm3=base_total_dem,
        baseline_total_shortage_mm3=round(sum(base_sho_vals), 6) if base_sho_vals else None,
        baseline_end_storage_mm3=base_stor,
        baseline_coverage_pct=compute_coverage_percentage(base_total_del, base_total_dem),
        scenario_total_supply_mm3=round(sum(scen_sup_vals), 6) if scen_sup_vals else None,
        scenario_total_demand_mm3=scen_total_dem,
        scenario_total_shortage_mm3=round(sum(scen_sho_vals), 6) if scen_sho_vals else None,
        scenario_end_storage_mm3=scen_stor_selected,
        scenario_coverage_pct=compute_coverage_percentage(scen_total_del, scen_total_dem),
        storage_low_end_mm3=stor_low,
        storage_central_end_mm3=stor_central,
        storage_high_end_mm3=stor_high,
        baseline_sector_totals_mm3=base_sec_accum if any_demand else None,
        scenario_sector_totals_mm3=scen_sec_accum if any_demand else None,
        depletion_window_months=depletion_window,
    )
