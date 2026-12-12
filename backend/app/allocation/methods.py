"""Pure deterministic water-allocation algorithms (no HTTP, no database)."""

import itertools
import math
from dataclasses import dataclass

from app.accounting.balance import compute_coverage_percentage
from app.core.constants import AllocationMethod, DataStatus, Sector

DEFAULT_PRIORITY_ORDER: tuple[Sector, ...] = (
    Sector.SERVICES,
    Sector.INDUSTRY,
    Sector.AGRICULTURE,
)

DEFAULT_OPTIMIZATION_WEIGHTS: dict[Sector, float] = {
    Sector.SERVICES: 3.0,
    Sector.INDUSTRY: 2.0,
    Sector.AGRICULTURE: 1.0,
}


@dataclass(frozen=True, slots=True)
class AllocationInput:
    """Inputs for comparing deterministic allocation methods."""

    available_supply_mm3: float
    demands_mm3: dict[Sector, float]
    priority_order: tuple[Sector, ...] = DEFAULT_PRIORITY_ORDER
    sector_weights: dict[Sector, float] | None = None
    min_delivered_mm3: dict[Sector, float] | None = None
    min_coverage_pct: dict[Sector, float] | None = None
    equity_weight: float = 0.5


@dataclass(frozen=True, slots=True)
class SectorAllocationOutput:
    """Per-sector outcome for one allocation method."""

    sector: Sector
    demand_mm3: float
    delivered_mm3: float
    unmet_mm3: float
    coverage_pct: float | None


@dataclass(frozen=True, slots=True)
class AllocationMethodResult:
    """Complete result for one allocation method."""

    method: AllocationMethod
    feasible: bool
    supply_total_mm3: float
    total_demand_mm3: float
    total_delivered_mm3: float
    total_unmet_mm3: float
    worst_served_coverage_pct: float | None
    binding_constraints: list[str]
    simulation_status: str
    sectors: dict[Sector, SectorAllocationOutput]


def _validate_allocation_input(inp: AllocationInput) -> None:
    if not math.isfinite(inp.available_supply_mm3) or inp.available_supply_mm3 < 0.0:
        raise ValueError("available_supply_mm3 must be a finite non-negative number")
    if not math.isfinite(inp.equity_weight) or inp.equity_weight < 0.0:
        raise ValueError("equity_weight must be a finite non-negative number")
    for sector in Sector:
        if sector not in inp.demands_mm3:
            raise ValueError(f"Missing demand for sector '{sector.value}'")
        dem = inp.demands_mm3[sector]
        if not math.isfinite(dem) or dem < 0.0:
            raise ValueError(f"Demand for sector '{sector.value}' must be finite and non-negative")
    if set(inp.priority_order) != set(Sector) or len(inp.priority_order) != len(Sector):
        raise ValueError("priority_order must contain each canonical sector exactly once")
    if inp.sector_weights:
        for sec, val in inp.sector_weights.items():
            if not math.isfinite(val) or val < 0.0:
                raise ValueError(f"sector_weights[{sec.value}] must be finite and non-negative")
    if inp.min_delivered_mm3:
        for sec, val in inp.min_delivered_mm3.items():
            if not math.isfinite(val) or val < 0.0:
                raise ValueError(f"min_delivered_mm3[{sec.value}] must be finite and non-negative")
    if inp.min_coverage_pct:
        for sec, val in inp.min_coverage_pct.items():
            if not math.isfinite(val) or val < 0.0 or val > 100.0:
                raise ValueError(f"min_coverage_pct[{sec.value}] must be in [0, 100]")


def _finalize_method_result(
    *,
    method: AllocationMethod,
    feasible: bool,
    supply_total_mm3: float,
    demands: dict[Sector, float],
    delivered_raw: dict[Sector, float],
    binding_constraints: list[str],
    simulation_status: str,
) -> AllocationMethodResult:
    # Enforce hard safety invariant: rounded sum must never exceed available_supply_mm3
    delivered = {sec: round(max(0.0, min(demands[sec], delivered_raw[sec])), 6) for sec in Sector}
    total_del = round(sum(delivered.values()), 6)
    if total_del > supply_total_mm3 + 1e-12:
        scale = supply_total_mm3 / total_del if total_del > 0.0 else 0.0
        delivered = {sec: round(val * scale, 6) for sec, val in delivered.items()}
        # Floor correction if 6-decimal rounding pushed sum above supply
        excess = round(sum(delivered.values()), 6) - supply_total_mm3
        if excess > 1e-12:
            ticks = math.ceil(excess * 1_000_000 - 1e-9)
            overflow = round(ticks / 1_000_000, 6)
            for sec in reversed(DEFAULT_PRIORITY_ORDER):
                if overflow <= 0.0:
                    break
                deduct = min(delivered[sec], overflow)
                delivered[sec] = round(delivered[sec] - deduct, 6)
                overflow = round(overflow - deduct, 6)

    sector_outputs: dict[Sector, SectorAllocationOutput] = {}
    positive_coverages: list[float] = []
    for sec in Sector:
        dem = round(demands[sec], 6)
        deliv = delivered[sec]
        unmet = round(max(0.0, dem - deliv), 6)
        cov = compute_coverage_percentage(deliv, dem)
        if cov is not None:
            positive_coverages.append(cov)
        sector_outputs[sec] = SectorAllocationOutput(
            sector=sec,
            demand_mm3=dem,
            delivered_mm3=deliv,
            unmet_mm3=unmet,
            coverage_pct=cov,
        )

    total_demand = round(sum(demands.values()), 6)
    total_delivered = round(sum(s.delivered_mm3 for s in sector_outputs.values()), 6)
    total_unmet = round(max(0.0, total_demand - total_delivered), 6)
    worst_cov = min(positive_coverages) if positive_coverages else None

    return AllocationMethodResult(
        method=method,
        feasible=feasible,
        supply_total_mm3=round(supply_total_mm3, 6),
        total_demand_mm3=total_demand,
        total_delivered_mm3=total_delivered,
        total_unmet_mm3=total_unmet,
        worst_served_coverage_pct=worst_cov,
        binding_constraints=binding_constraints,
        simulation_status=simulation_status,
        sectors=sector_outputs,
    )


def allocate_proportional(inp: AllocationInput) -> AllocationMethodResult:
    """Allocate supply proportionally to each sector's demand."""
    _validate_allocation_input(inp)
    total_demand = sum(inp.demands_mm3.values())
    supply = inp.available_supply_mm3
    binding: list[str] = []

    if total_demand <= 0.0:
        delivered = {s: 0.0 for s in Sector}
        binding.append("zero_total_demand")
    elif supply <= 0.0:
        delivered = {s: 0.0 for s in Sector}
        binding.append("zero_available_supply")
    elif supply >= total_demand:
        delivered = {s: inp.demands_mm3[s] for s in Sector}
        binding.append("demand_fully_satisfied")
    else:
        ratio = supply / total_demand
        delivered = {s: inp.demands_mm3[s] * ratio for s in Sector}
        binding.append("available_supply_cap")

    return _finalize_method_result(
        method=AllocationMethod.PROPORTIONAL,
        feasible=True,
        supply_total_mm3=supply,
        demands=inp.demands_mm3,
        delivered_raw=delivered,
        binding_constraints=binding,
        simulation_status=DataStatus.SIMULATED.value,
    )


def allocate_strict_priority(inp: AllocationInput) -> AllocationMethodResult:
    """Allocate supply sequentially in strict sector priority order."""
    _validate_allocation_input(inp)
    remaining = inp.available_supply_mm3
    total_demand = sum(inp.demands_mm3.values())
    delivered: dict[Sector, float] = {s: 0.0 for s in Sector}
    binding: list[str] = []

    if total_demand <= 0.0:
        binding.append("zero_total_demand")
    elif remaining <= 0.0:
        binding.append("zero_available_supply")
    else:
        for sec in inp.priority_order:
            dem = inp.demands_mm3[sec]
            alloc = min(dem, remaining)
            delivered[sec] = alloc
            remaining = max(0.0, remaining - alloc)
            if alloc < dem:
                binding.append(f"supply_exhausted_at_{sec.value}")
        if inp.available_supply_mm3 >= total_demand:
            binding.append("demand_fully_satisfied")

    return _finalize_method_result(
        method=AllocationMethod.STRICT_PRIORITY,
        feasible=True,
        supply_total_mm3=inp.available_supply_mm3,
        demands=inp.demands_mm3,
        delivered_raw=delivered,
        binding_constraints=binding,
        simulation_status=DataStatus.SIMULATED.value,
    )


def allocate_optimized(inp: AllocationInput) -> AllocationMethodResult:
    """Solve deterministic LP maximizing weighted delivery and min-coverage equity.

    Solves the linear program exactly over all polytope vertex breakpoints of
    min_coverage_ratio m in [0, 1]:
        maximize    sum_s(w_s * x_s) + equity_scale * m
        subject to  min_req_s <= x_s <= demand_s
                    x_s >= demand_s * m        (for demand_s > 0)
                    sum_s(x_s) <= supply
                    0 <= m <= 1
    """
    _validate_allocation_input(inp)
    supply = inp.available_supply_mm3
    total_demand = sum(inp.demands_mm3.values())
    weights = inp.sector_weights if inp.sector_weights is not None else DEFAULT_OPTIMIZATION_WEIGHTS
    priority_rank = {sec: idx for idx, sec in enumerate(inp.priority_order)}

    min_req: dict[Sector, float] = {}
    for sec in Sector:
        dem = inp.demands_mm3[sec]
        floor_vol = (inp.min_delivered_mm3 or {}).get(sec, 0.0)
        floor_pct = ((inp.min_coverage_pct or {}).get(sec, 0.0) / 100.0) * dem
        min_req[sec] = max(floor_vol, floor_pct)

    infeasible_reasons: list[str] = []
    for sec in Sector:
        if min_req[sec] > inp.demands_mm3[sec] + 1e-9:
            infeasible_reasons.append(f"minimum_floor_exceeds_demand:{sec.value}")
    if sum(min_req.values()) > supply + 1e-9:
        infeasible_reasons.append("minimum_floors_exceed_available_supply")

    if infeasible_reasons:
        return _finalize_method_result(
            method=AllocationMethod.OPTIMIZED,
            feasible=False,
            supply_total_mm3=supply,
            demands=inp.demands_mm3,
            delivered_raw={s: 0.0 for s in Sector},
            binding_constraints=["infeasible_constraints", *infeasible_reasons],
            simulation_status="INFEASIBLE",
        )

    eff_min = {sec: min(inp.demands_mm3[sec], min_req[sec]) for sec in Sector}
    eff_min_sum = sum(eff_min.values())
    if eff_min_sum > supply and eff_min_sum > 0.0:
        scale = supply / eff_min_sum
        eff_min = {sec: val * scale for sec, val in eff_min.items()}

    binding: list[str] = []
    if total_demand <= 0.0:
        delivered = {s: 0.0 for s in Sector}
        binding.append("zero_total_demand")
    elif supply <= 0.0:
        delivered = {s: 0.0 for s in Sector}
        binding.append("zero_available_supply")
    elif supply >= total_demand:
        delivered = {s: inp.demands_mm3[s] for s in Sector}
        binding.append("demand_fully_satisfied")
    else:
        pos_sectors = [sec for sec in inp.priority_order if inp.demands_mm3[sec] > 0.0]
        equity_scale = max(1.0, total_demand) * inp.equity_weight
        greedy_order = sorted(
            pos_sectors,
            key=lambda s: (-weights.get(s, 1.0), priority_rank[s]),
        )

        # Enumerate all possible vertex breakpoints for min_coverage_ratio m in [0, 1]
        candidates_m: list[float] = [0.0, 1.0]
        for sec in pos_sectors:
            candidates_m.append(min(1.0, max(0.0, eff_min[sec] / inp.demands_mm3[sec])))

        # Partition each positive sector into: 0=demand cap, 1=min floor, 2=equity line d_s * m
        for assignment in itertools.product((0, 1, 2), repeat=len(pos_sectors)):
            fixed_sum = 0.0
            equity_denom = 0.0
            for sec, role in zip(pos_sectors, assignment, strict=True):
                if role == 0:
                    fixed_sum += inp.demands_mm3[sec]
                elif role == 1:
                    fixed_sum += eff_min[sec]
                else:
                    equity_denom += inp.demands_mm3[sec]
            if equity_denom > 0.0:
                m_val = (supply - fixed_sum) / equity_denom
                if -1e-9 <= m_val <= 1.0 + 1e-9:
                    candidates_m.append(min(1.0, max(0.0, m_val)))

        best_obj = -math.inf
        best_m = -1.0
        best_delivered: dict[Sector, float] = {s: 0.0 for s in Sector}

        for m_val in candidates_m:
            lower = {
                sec: (max(eff_min[sec], inp.demands_mm3[sec] * m_val) if inp.demands_mm3[sec] > 0.0 else 0.0)
                for sec in Sector
            }
            lower_sum = sum(lower.values())
            if lower_sum > supply + 1e-9:
                continue
            if lower_sum > supply and lower_sum > 0.0:
                scale = supply / lower_sum
                lower = {sec: val * scale for sec, val in lower.items()}
                lower_sum = supply

            x = dict(lower)
            rem = max(0.0, supply - lower_sum)
            for sec in greedy_order:
                if rem <= 0.0:
                    break
                headroom = max(0.0, inp.demands_mm3[sec] - x[sec])
                add = min(headroom, rem)
                x[sec] += add
                rem -= add

            actual_m = min((x[sec] / inp.demands_mm3[sec] for sec in pos_sectors), default=0.0)
            obj = sum(weights.get(sec, 1.0) * x[sec] for sec in Sector) + equity_scale * actual_m
            if (obj > best_obj + 1e-11) or (abs(obj - best_obj) <= 1e-11 and actual_m > best_m + 1e-11):
                best_obj = obj
                best_m = actual_m
                best_delivered = x

        delivered = best_delivered
        binding.append("available_supply_cap")

    for sec in Sector:
        if min_req[sec] > 0.0 and abs(delivered[sec] - min_req[sec]) <= 1e-5:
            binding.append(f"min_floor_binding:{sec.value}")

    return _finalize_method_result(
        method=AllocationMethod.OPTIMIZED,
        feasible=True,
        supply_total_mm3=supply,
        demands=inp.demands_mm3,
        delivered_raw=delivered,
        binding_constraints=binding,
        simulation_status=DataStatus.SIMULATED.value,
    )


def compare_allocation_methods(
    inp: AllocationInput,
    methods: list[AllocationMethod] | None = None,
) -> list[AllocationMethodResult]:
    """Run requested allocation methods deterministically on identical inputs."""
    selected = methods or [
        AllocationMethod.PROPORTIONAL,
        AllocationMethod.STRICT_PRIORITY,
        AllocationMethod.OPTIMIZED,
    ]
    dispatch = {
        AllocationMethod.PROPORTIONAL: allocate_proportional,
        AllocationMethod.STRICT_PRIORITY: allocate_strict_priority,
        AllocationMethod.OPTIMIZED: allocate_optimized,
    }
    return [dispatch[m](inp) for m in selected]
