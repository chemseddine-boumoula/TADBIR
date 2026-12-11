"""Pure deterministic water-allocation algorithms (no HTTP, no database)."""

from dataclasses import dataclass

import pulp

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
    if inp.available_supply_mm3 < 0.0:
        raise ValueError("available_supply_mm3 cannot be negative")
    for sector in Sector:
        if sector not in inp.demands_mm3:
            raise ValueError(f"Missing demand for sector '{sector.value}'")
        if inp.demands_mm3[sector] < 0.0:
            raise ValueError(f"Demand for sector '{sector.value}' cannot be negative")
    if set(inp.priority_order) != set(Sector) or len(inp.priority_order) != len(Sector):
        raise ValueError("priority_order must contain each canonical sector exactly once")
    if inp.min_delivered_mm3:
        for sec, val in inp.min_delivered_mm3.items():
            if val < 0.0:
                raise ValueError(f"min_delivered_mm3[{sec.value}] cannot be negative")
    if inp.min_coverage_pct:
        for sec, val in inp.min_coverage_pct.items():
            if val < 0.0 or val > 100.0:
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
    total_del = sum(delivered.values())
    if total_del > supply_total_mm3 + 1e-9:
        scale = supply_total_mm3 / total_del if total_del > 0 else 0.0
        delivered = {sec: round(val * scale, 6) for sec, val in delivered.items()}
        # Floor correction if rounding pushed by 1e-6
        overflow = round(sum(delivered.values()) - supply_total_mm3, 6)
        if overflow > 0.0:
            for sec in reversed(DEFAULT_PRIORITY_ORDER):
                if delivered[sec] >= overflow:
                    delivered[sec] = round(delivered[sec] - overflow, 6)
                    break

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
    """Solve deterministic LP maximizing weighted delivery and min-coverage equity."""
    _validate_allocation_input(inp)
    supply = inp.available_supply_mm3
    total_demand = sum(inp.demands_mm3.values())
    weights = inp.sector_weights or DEFAULT_OPTIMIZATION_WEIGHTS

    # Check hard floor feasibility upfront & via LP
    min_req: dict[Sector, float] = {}
    for sec in Sector:
        dem = inp.demands_mm3[sec]
        floor_vol = (inp.min_delivered_mm3 or {}).get(sec, 0.0)
        floor_pct = ((inp.min_coverage_pct or {}).get(sec, 0.0) / 100.0) * dem
        min_req[sec] = max(floor_vol, floor_pct)

    prob = pulp.LpProblem("tadbir_water_allocation", pulp.LpMaximize)
    x = {
        sec: pulp.LpVariable(
            f"deliver_{sec.value}",
            lowBound=0.0,
            upBound=inp.demands_mm3[sec],
            cat="Continuous",
        )
        for sec in Sector
    }
    min_cov_var = pulp.LpVariable("min_coverage_ratio", lowBound=0.0, upBound=1.0, cat="Continuous")

    # Objective: weighted delivered volume + equity floor term
    equity_scale = max(1.0, total_demand) * inp.equity_weight
    prob += (
        pulp.lpSum(weights.get(sec, 1.0) * x[sec] for sec in Sector)
        + equity_scale * min_cov_var
    ), "weighted_delivery_and_equity"

    # Supply cap
    prob += pulp.lpSum(x[sec] for sec in Sector) <= supply, "available_supply_cap"

    # Equity linking & minimum sector floors
    for sec in Sector:
        dem = inp.demands_mm3[sec]
        if dem > 0.0:
            prob += x[sec] >= dem * min_cov_var, f"equity_link_{sec.value}"
        if min_req[sec] > 0.0:
            prob += x[sec] >= min_req[sec], f"min_floor_{sec.value}"

    solver = pulp.PULP_CBC_CMD(msg=False)
    prob.solve(solver)
    lp_status = pulp.LpStatus[prob.status]

    if lp_status != "Optimal":
        binding = [f"infeasible_constraints:{lp_status.lower()}"]
        if sum(min_req.values()) > supply:
            binding.append("minimum_floors_exceed_available_supply")
        for sec in Sector:
            if min_req[sec] > inp.demands_mm3[sec]:
                binding.append(f"minimum_floor_exceeds_demand:{sec.value}")
        return _finalize_method_result(
            method=AllocationMethod.OPTIMIZED,
            feasible=False,
            supply_total_mm3=supply,
            demands=inp.demands_mm3,
            delivered_raw={s: 0.0 for s in Sector},
            binding_constraints=binding,
            simulation_status="INFEASIBLE",
        )

    delivered = {sec: float(pulp.value(x[sec]) or 0.0) for sec in Sector}
    binding: list[str] = []
    if total_demand <= 0.0:
        binding.append("zero_total_demand")
    elif supply <= 0.0:
        binding.append("zero_available_supply")
    elif supply >= total_demand:
        binding.append("demand_fully_satisfied")
    else:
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
