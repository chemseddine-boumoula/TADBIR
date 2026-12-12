"""Pure wilaya and national aggregation functions preserving double-counting invariants."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.accounting.balance import compute_coverage_percentage
from app.resources.domain import (
    AssetRecord,
    ServiceShareRecord,
    TransferRecord,
    aggregate_national_resources,
    summarize_wilaya_resources,
)


@dataclass(frozen=True, slots=True)
class WilayaAccountingSnapshot:
    """Pure monthly accounting summary for one wilaya."""

    wilaya_code: str
    hosted_capacity_mm3: float | None
    hosted_storage_mm3: float | None
    served_supply_mm3: float | None
    net_transfer_mm3: float
    effective_supply_mm3: float | None
    demand_mm3: float | None
    delivered_mm3: float | None
    shortage_mm3: float | None
    coverage_pct: float | None


@dataclass(frozen=True, slots=True)
class NationalAccountingSnapshot:
    """Pure national accounting summary over unique assets and wilaya demands."""

    unique_asset_count: int
    total_hosted_capacity_mm3: float
    total_hosted_storage_mm3: float
    total_served_supply_mm3: float
    total_transfer_gross_mm3: float
    total_transfer_loss_mm3: float
    total_demand_mm3: float | None
    total_delivered_mm3: float | None
    total_shortage_mm3: float | None
    coverage_pct: float | None


def compute_wilaya_accounting_snapshot(
    wilaya_code: str,
    assets_by_id: dict[int, AssetRecord],
    service_links: Sequence[ServiceShareRecord],
    transfers: Sequence[TransferRecord],
    demand_mm3: float | None,
) -> WilayaAccountingSnapshot:
    """Compute hosted vs. served accounting and coverage for one wilaya without double counting."""
    res = summarize_wilaya_resources(wilaya_code, assets_by_id, service_links, transfers)
    eff_supply = res.effective_available_supply_mm3

    if eff_supply is None or demand_mm3 is None:
        delivered = None
        shortage = None
        coverage = None
    else:
        delivered = round(min(eff_supply, demand_mm3), 6)
        shortage = round(max(0.0, demand_mm3 - delivered), 6)
        coverage = compute_coverage_percentage(delivered, demand_mm3)

    return WilayaAccountingSnapshot(
        wilaya_code=wilaya_code,
        hosted_capacity_mm3=res.hosted_capacity_mm3,
        hosted_storage_mm3=res.hosted_storage_mm3,
        served_supply_mm3=res.served_volume_mm3,
        net_transfer_mm3=res.net_transfer_mm3,
        effective_supply_mm3=eff_supply,
        demand_mm3=demand_mm3,
        delivered_mm3=delivered,
        shortage_mm3=shortage,
        coverage_pct=coverage,
    )


def compute_national_accounting_snapshot(
    unique_assets: Sequence[AssetRecord],
    service_links: Sequence[ServiceShareRecord],
    transfers: Sequence[TransferRecord],
    wilaya_demands: dict[str, float | None],
) -> NationalAccountingSnapshot:
    """Compute national accounting totals across unique assets without double counting."""
    nat = aggregate_national_resources(unique_assets, service_links, transfers)

    known_demands = [v for v in wilaya_demands.values() if v is not None]
    if not known_demands:
        return NationalAccountingSnapshot(
            unique_asset_count=nat.unique_asset_count,
            total_hosted_capacity_mm3=nat.total_hosted_capacity_mm3,
            total_hosted_storage_mm3=nat.total_hosted_storage_mm3,
            total_served_supply_mm3=nat.total_served_volume_mm3,
            total_transfer_gross_mm3=nat.total_transfer_gross_mm3,
            total_transfer_loss_mm3=nat.total_transfer_loss_mm3,
            total_demand_mm3=None,
            total_delivered_mm3=None,
            total_shortage_mm3=None,
            coverage_pct=None,
        )

    total_demand = round(sum(known_demands), 6)
    net_national_supply = max(0.0, nat.total_served_volume_mm3 - nat.total_transfer_loss_mm3)
    delivered = round(min(net_national_supply, total_demand), 6)
    shortage = round(max(0.0, total_demand - delivered), 6)
    coverage = compute_coverage_percentage(delivered, total_demand)

    return NationalAccountingSnapshot(
        unique_asset_count=nat.unique_asset_count,
        total_hosted_capacity_mm3=nat.total_hosted_capacity_mm3,
        total_hosted_storage_mm3=nat.total_hosted_storage_mm3,
        total_served_supply_mm3=nat.total_served_volume_mm3,
        total_transfer_gross_mm3=nat.total_transfer_gross_mm3,
        total_transfer_loss_mm3=nat.total_transfer_loss_mm3,
        total_demand_mm3=total_demand,
        total_delivered_mm3=delivered,
        total_shortage_mm3=shortage,
        coverage_pct=coverage,
    )
