"""Pure monthly water-balance accounting functions (no HTTP, no database)."""

import math
from dataclasses import dataclass

from app.core.constants import InflowCase

INFLOW_CASE_MULTIPLIERS: dict[InflowCase, float] = {
    InflowCase.LOW: 0.80,
    InflowCase.CENTRAL: 1.00,
    InflowCase.HIGH: 1.20,
}


@dataclass(frozen=True, slots=True)
class MonthlyBalanceInput:
    """Inputs for a single monthly water-balance step (all volumes in Mm3)."""

    gross_supply_mm3: float | None
    demand_mm3: float | None
    initial_storage_mm3: float | None = None
    storage_capacity_mm3: float | None = None
    dead_storage_mm3: float = 0.0
    net_transfer_mm3: float = 0.0
    loss_fraction: float = 0.0
    evaporation_mm3: float = 0.0
    extra_supply_mm3: float = 0.0
    supply_cut_mm3: float = 0.0


@dataclass(frozen=True, slots=True)
class MonthlyBalanceOutput:
    """Outputs of a single monthly water-balance step (preserving missing values)."""

    available_gross_supply_mm3: float | None
    net_supply_after_loss_mm3: float | None
    distribution_loss_mm3: float | None
    demand_mm3: float | None
    delivered_mm3: float | None
    shortage_mm3: float | None
    surplus_mm3: float | None
    spill_mm3: float | None
    coverage_pct: float | None
    end_storage_mm3: float | None


def compute_coverage_percentage(
    delivered_mm3: float | None,
    demand_mm3: float | None,
) -> float | None:
    """Compute demand coverage %; returns None if data is missing or demand <= 0."""
    if delivered_mm3 is None or demand_mm3 is None:
        return None
    if demand_mm3 <= 0.0:
        return None
    return round((delivered_mm3 / demand_mm3) * 100.0, 2)


def apply_inflow_case(value_mm3: float | None, inflow_case: InflowCase) -> float | None:
    """Scale supply/inflow deterministically for low/central/high regime, preserving None."""
    if value_mm3 is None:
        return None
    return round(value_mm3 * INFLOW_CASE_MULTIPLIERS[inflow_case], 6)


def compute_monthly_water_balance(inp: MonthlyBalanceInput) -> MonthlyBalanceOutput:
    """Evaluate one monthly water-balance step with strict mass balance and missing-data preservation."""
    if inp.loss_fraction < 0.0 or inp.loss_fraction > 1.0:
        raise ValueError(f"loss_fraction must be in [0, 1], got {inp.loss_fraction}")
    if inp.dead_storage_mm3 < 0.0:
        raise ValueError("dead_storage_mm3 cannot be negative")
    if inp.extra_supply_mm3 < 0.0 or inp.supply_cut_mm3 < 0.0:
        raise ValueError("extra_supply_mm3 and supply_cut_mm3 must be non-negative")
    if inp.evaporation_mm3 < 0.0:
        raise ValueError("evaporation_mm3 cannot be negative")
    if inp.gross_supply_mm3 is not None and inp.gross_supply_mm3 < 0.0:
        raise ValueError("gross_supply_mm3 cannot be negative")
    if inp.demand_mm3 is not None and inp.demand_mm3 < 0.0:
        raise ValueError("demand_mm3 cannot be negative")
    if inp.storage_capacity_mm3 is not None and inp.storage_capacity_mm3 < inp.dead_storage_mm3:
        raise ValueError("storage_capacity_mm3 cannot be less than dead_storage_mm3")

    # Missing supply stays missing
    if inp.gross_supply_mm3 is None:
        return MonthlyBalanceOutput(
            available_gross_supply_mm3=None,
            net_supply_after_loss_mm3=None,
            distribution_loss_mm3=None,
            demand_mm3=inp.demand_mm3,
            delivered_mm3=None,
            shortage_mm3=None,
            surplus_mm3=None,
            spill_mm3=None,
            coverage_pct=None,
            end_storage_mm3=inp.initial_storage_mm3,
        )

    available_gross = max(
        0.0,
        inp.gross_supply_mm3 + inp.net_transfer_mm3 + inp.extra_supply_mm3 - inp.supply_cut_mm3,
    )
    dist_loss = available_gross * inp.loss_fraction
    net_flow = available_gross * (1.0 - inp.loss_fraction)

    # Missing demand stays missing: supply metrics are known, demand/shortage/coverage remain None
    if inp.demand_mm3 is None:
        return MonthlyBalanceOutput(
            available_gross_supply_mm3=round(available_gross, 6),
            net_supply_after_loss_mm3=round(net_flow, 6),
            distribution_loss_mm3=round(dist_loss, 6),
            demand_mm3=None,
            delivered_mm3=None,
            shortage_mm3=None,
            surplus_mm3=None,
            spill_mm3=None,
            coverage_pct=None,
            end_storage_mm3=inp.initial_storage_mm3,
        )

    if inp.initial_storage_mm3 is None:
        delivered = min(net_flow, inp.demand_mm3)
        shortage = max(0.0, inp.demand_mm3 - delivered)
        surplus = max(0.0, net_flow - delivered)
        return MonthlyBalanceOutput(
            available_gross_supply_mm3=round(available_gross, 6),
            net_supply_after_loss_mm3=round(net_flow, 6),
            distribution_loss_mm3=round(dist_loss, 6),
            demand_mm3=round(inp.demand_mm3, 6),
            delivered_mm3=round(delivered, 6),
            shortage_mm3=round(shortage, 6),
            surplus_mm3=round(surplus, 6),
            spill_mm3=None,
            coverage_pct=compute_coverage_percentage(delivered, inp.demand_mm3),
            end_storage_mm3=None,
        )

    # With reservoir storage buffer
    storage_after_evap = max(inp.dead_storage_mm3, inp.initial_storage_mm3 - inp.evaporation_mm3)
    usable_storage = max(0.0, storage_after_evap - inp.dead_storage_mm3)
    storage_deliverable = usable_storage * (1.0 - inp.loss_fraction)

    if net_flow >= inp.demand_mm3:
        delivered = inp.demand_mm3
        shortage = 0.0
        surplus = net_flow - inp.demand_mm3
        raw_end_storage = storage_after_evap + surplus
    else:
        deficit = inp.demand_mm3 - net_flow
        from_storage_net = min(storage_deliverable, deficit)
        delivered = net_flow + from_storage_net
        shortage = max(0.0, inp.demand_mm3 - delivered)
        surplus = 0.0
        denom = 1.0 - inp.loss_fraction
        drawdown_gross = from_storage_net / denom if denom > 0.0 else 0.0
        raw_end_storage = max(inp.dead_storage_mm3, storage_after_evap - drawdown_gross)

    spill = 0.0
    if inp.storage_capacity_mm3 is not None and raw_end_storage > inp.storage_capacity_mm3:
        spill = raw_end_storage - inp.storage_capacity_mm3
        end_storage = inp.storage_capacity_mm3
    else:
        end_storage = raw_end_storage

    return MonthlyBalanceOutput(
        available_gross_supply_mm3=round(available_gross, 6),
        net_supply_after_loss_mm3=round(net_flow, 6),
        distribution_loss_mm3=round(dist_loss, 6),
        demand_mm3=round(inp.demand_mm3, 6),
        delivered_mm3=round(delivered, 6),
        shortage_mm3=round(shortage, 6),
        surplus_mm3=round(surplus, 6),
        spill_mm3=round(spill, 6),
        coverage_pct=compute_coverage_percentage(delivered, inp.demand_mm3),
        end_storage_mm3=round(end_storage, 6),
    )


def estimate_depletion_window_months(
    initial_storage_mm3: float | None,
    storage_trajectory: list[float | None],
    dead_storage_mm3: float = 0.0,
) -> int | None:
    """Estimate months until usable storage depletes to dead storage, or None if non-depleting."""
    if initial_storage_mm3 is None or not storage_trajectory:
        return None
    if initial_storage_mm3 <= dead_storage_mm3 + 1e-6:
        return 0

    for idx, level in enumerate(storage_trajectory, start=1):
        if level is None:
            return None
        if level <= dead_storage_mm3 + 1e-6:
            return idx

    end_storage = storage_trajectory[-1]
    if end_storage is None:
        return None

    net_drawdown = initial_storage_mm3 - end_storage
    if net_drawdown <= 1e-6:
        return None

    monthly_drawdown = net_drawdown / len(storage_trajectory)
    remaining_usable = max(0.0, end_storage - dead_storage_mm3)
    additional_months = math.ceil(remaining_usable / monthly_drawdown)
    return len(storage_trajectory) + additional_months
