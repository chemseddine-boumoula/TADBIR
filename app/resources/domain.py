"""Pure domain logic for water-resource attribution and double-counting prevention."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class AssetRecord:
    """Pure representation of a unique physical water asset."""

    id: int
    code: str
    name: str
    asset_type: str
    host_wilaya_code: str
    design_capacity_mm3: float | None
    latest_storage_mm3: float | None
    latest_production_mm3: float | None
    latest_release_mm3: float | None = None


@dataclass(frozen=True, slots=True)
class ServiceShareRecord:
    """Pure representation of an asset-to-wilaya service allocation share."""

    asset_id: int
    wilaya_code: str
    period_start: date
    period_end: date
    service_share: float


@dataclass(frozen=True, slots=True)
class TransferRecord:
    """Pure representation of an inter-wilaya water transfer."""

    from_wilaya_code: str
    to_wilaya_code: str
    volume_mm3: float
    loss_fraction: float = 0.0


@dataclass(frozen=True, slots=True)
class WilayaResourceSummary:
    """Separated hosted capacity/storage and served supply for one wilaya."""

    wilaya_code: str
    hosted_asset_count: int
    served_asset_count: int
    hosted_capacity_mm3: float | None
    hosted_storage_mm3: float | None
    served_volume_mm3: float | None
    transfer_in_mm3: float
    transfer_out_mm3: float
    net_transfer_mm3: float
    effective_available_supply_mm3: float | None


@dataclass(frozen=True, slots=True)
class NationalResourceSummary:
    """National totals computed strictly over unique assets without double counting."""

    unique_asset_count: int
    total_hosted_capacity_mm3: float
    total_hosted_storage_mm3: float
    total_served_volume_mm3: float
    total_transfer_gross_mm3: float
    total_transfer_loss_mm3: float


def validate_service_shares(
    shares: Sequence[float],
    *,
    tolerance: float = 1e-6,
    require_sum_one: bool = True,
) -> None:
    """Validate that service shares lie in [0, 1] and sum to 1.0 per asset and period."""
    if not shares:
        raise ValueError("Service shares cannot be empty")
    for share in shares:
        if share < 0.0 or share > 1.0:
            raise ValueError(f"Service share {share} must be between 0.0 and 1.0")
    total = sum(shares)
    if require_sum_one and abs(total - 1.0) > tolerance:
        raise ValueError(f"Service shares must sum to 1.0, got {total:.6f}")
    if total > 1.0 + tolerance:
        raise ValueError(f"Service shares exceed 1.0, got {total:.6f}")


def validate_asset_period_shares(links: Iterable[ServiceShareRecord]) -> None:
    """Validate that every (asset_id, period_start, period_end) group sums to 1.0."""
    grouped: dict[tuple[int, date, date], list[float]] = defaultdict(list)
    for link in links:
        grouped[(link.asset_id, link.period_start, link.period_end)].append(link.service_share)

    for (asset_id, period_start, period_end), shares in grouped.items():
        try:
            validate_service_shares(shares, require_sum_one=True)
        except ValueError as exc:
            raise ValueError(
                f"Asset {asset_id} ({period_start}..{period_end}): {exc}"
            ) from exc


def compute_served_volume(asset_volume_mm3: float | None, service_share: float) -> float | None:
    """Compute served volume = asset_volume * service_share, preserving missing data."""
    if service_share < 0.0 or service_share > 1.0:
        raise ValueError(f"Invalid service_share {service_share}")
    if asset_volume_mm3 is None:
        return None
    return round(asset_volume_mm3 * service_share, 6)


def _asset_supply_basis(asset: AssetRecord) -> float | None:
    """Return monthly supply volume basis for an asset, preserving missing values."""
    if asset.latest_production_mm3 is not None:
        return asset.latest_production_mm3
    if asset.latest_release_mm3 is not None:
        return asset.latest_release_mm3
    return asset.latest_storage_mm3


def summarize_wilaya_resources(
    wilaya_code: str,
    all_assets_by_id: dict[int, AssetRecord],
    service_links: Sequence[ServiceShareRecord],
    transfers: Sequence[TransferRecord],
) -> WilayaResourceSummary:
    """Compute hosted vs served totals and transfers for a single wilaya without double counting."""
    hosted_assets = [a for a in all_assets_by_id.values() if a.host_wilaya_code == wilaya_code]
    cap_values = [a.design_capacity_mm3 for a in hosted_assets if a.design_capacity_mm3 is not None]
    stor_values = [a.latest_storage_mm3 for a in hosted_assets if a.latest_storage_mm3 is not None]

    hosted_capacity = round(sum(cap_values), 6) if cap_values else None
    hosted_storage = round(sum(stor_values), 6) if stor_values else None

    # Deduplicate service links per asset_id for the latest/selected period if multiple periods passed
    wilaya_links = [lnk for lnk in service_links if lnk.wilaya_code == wilaya_code]
    served_asset_ids: set[int] = set()
    served_parts: list[float] = []
    for lnk in wilaya_links:
        asset = all_assets_by_id.get(lnk.asset_id)
        if asset is None:
            continue
        served_asset_ids.add(asset.id)
        vol = compute_served_volume(_asset_supply_basis(asset), lnk.service_share)
        if vol is not None:
            served_parts.append(vol)

    served_volume = round(sum(served_parts), 6) if served_parts else None

    transfer_in = round(
        sum(t.volume_mm3 * (1.0 - t.loss_fraction) for t in transfers if t.to_wilaya_code == wilaya_code),
        6,
    )
    transfer_out = round(
        sum(t.volume_mm3 for t in transfers if t.from_wilaya_code == wilaya_code),
        6,
    )
    net_transfer = round(transfer_in - transfer_out, 6)

    if served_volume is None and transfer_in == 0.0 and transfer_out == 0.0:
        effective_supply = None
    else:
        effective_supply = round(max(0.0, (served_volume or 0.0) + net_transfer), 6)

    return WilayaResourceSummary(
        wilaya_code=wilaya_code,
        hosted_asset_count=len(hosted_assets),
        served_asset_count=len(served_asset_ids),
        hosted_capacity_mm3=hosted_capacity,
        hosted_storage_mm3=hosted_storage,
        served_volume_mm3=served_volume,
        transfer_in_mm3=transfer_in,
        transfer_out_mm3=transfer_out,
        net_transfer_mm3=net_transfer,
        effective_available_supply_mm3=effective_supply,
    )


def aggregate_national_resources(
    unique_assets: Sequence[AssetRecord],
    service_links: Sequence[ServiceShareRecord],
    transfers: Sequence[TransferRecord],
) -> NationalResourceSummary:
    """Aggregate national totals strictly once per unique asset."""
    seen_ids: set[int] = set()
    dedup_assets: dict[int, AssetRecord] = {}
    for asset in unique_assets:
        if asset.id not in seen_ids:
            seen_ids.add(asset.id)
            dedup_assets[asset.id] = asset

    total_cap = round(
        sum(a.design_capacity_mm3 for a in dedup_assets.values() if a.design_capacity_mm3 is not None),
        6,
    )
    total_storage = round(
        sum(a.latest_storage_mm3 for a in dedup_assets.values() if a.latest_storage_mm3 is not None),
        6,
    )

    served_total = 0.0
    for lnk in service_links:
        asset = dedup_assets.get(lnk.asset_id)
        if asset is None:
            continue
        part = compute_served_volume(_asset_supply_basis(asset), lnk.service_share)
        if part is not None:
            served_total += part

    gross_transfer = round(sum(t.volume_mm3 for t in transfers), 6)
    loss_transfer = round(sum(t.volume_mm3 * t.loss_fraction for t in transfers), 6)

    return NationalResourceSummary(
        unique_asset_count=len(dedup_assets),
        total_hosted_capacity_mm3=total_cap,
        total_hosted_storage_mm3=total_storage,
        total_served_volume_mm3=round(served_total, 6),
        total_transfer_gross_mm3=gross_transfer,
        total_transfer_loss_mm3=loss_transfer,
    )
