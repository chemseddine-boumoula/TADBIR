"""Application services for water assets, observations, and national overview."""

from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.core.constants import CANONICAL_VOLUME_UNIT, DataQuality, DataStatus, Sector, validate_wilaya_code
from app.core.errors import ValidationError
from app.persistence.models import AssetServiceLink, Observation, SectorDemand, Transfer, WaterAsset
from app.persistence.repositories import ResourceRepository, WilayaRepository
from app.resources.domain import (
    AssetRecord,
    ServiceShareRecord,
    TransferRecord,
    WilayaResourceSummary,
    aggregate_national_resources,
    compute_served_volume,
    summarize_wilaya_resources,
)
from app.schemas.common import SectorBreakdown
from app.schemas.overview import NationalOverviewTotals, OverviewResponse, OverviewWilayaItem
from app.schemas.resources import (
    AssetListResponse,
    AssetSummary,
    ObservationItem,
    ObservationListResponse,
    ReservoirSummary,
    ServiceShareSummary,
)
from app.schemas.wilaya import WilayaLatestDemand

VALID_OVERVIEW_LAYERS = frozenset({"coverage", "storage", "demand", "assets"})
VALID_ASSET_ROLES = frozenset({"hosted", "serves"})


def _validate_wilaya_or_raise(code: str) -> str:
    try:
        return validate_wilaya_code(code)
    except ValueError as exc:
        raise ValidationError(
            message="Invalid wilaya code",
            details=[{"field": "wilaya", "issue": str(exc)}],
        ) from exc


def latest_links_per_asset(links: list[AssetServiceLink]) -> list[AssetServiceLink]:
    """Keep only the most recent period's service links per asset."""
    latest_period: dict[int, tuple[date, date]] = {}
    for lnk in links:
        key = (lnk.period_start, lnk.period_end)
        if lnk.asset_id not in latest_period or key > latest_period[lnk.asset_id]:
            latest_period[lnk.asset_id] = key
    return [lnk for lnk in links if (lnk.period_start, lnk.period_end) == latest_period[lnk.asset_id]]


def latest_transfers(transfers: list[Transfer]) -> list[Transfer]:
    """Keep transfers from the most recent period so multi-month records do not stack."""
    if not transfers:
        return []
    max_period = max((t.period_start, t.period_end) for t in transfers)
    return [t for t in transfers if (t.period_start, t.period_end) == max_period]


def latest_demands_by_wilaya(demands: list[SectorDemand]) -> dict[str, WilayaLatestDemand]:
    """Group sector demands into the latest monthly snapshot per wilaya."""
    by_wilaya_period: dict[str, dict[tuple[date, date], list[SectorDemand]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for row in demands:
        by_wilaya_period[row.wilaya_code][(row.period_start, row.period_end)].append(row)

    result: dict[str, WilayaLatestDemand] = {}
    for w_code, periods in by_wilaya_period.items():
        latest_key = max(periods.keys())
        rows = periods[latest_key]
        sector_totals = {s.value: 0.0 for s in Sector}
        statuses: set[str] = set()
        qualities: set[str] = set()
        for row in rows:
            sector_totals[row.sector] = round(sector_totals.get(row.sector, 0.0) + row.value, 6)
            statuses.add(row.status)
            qualities.add(row.quality)

        total_mm3 = round(sum(sector_totals.values()), 6)
        status_val = DataStatus(next(iter(statuses))) if len(statuses) == 1 else DataStatus.SIMULATED
        quality_val = DataQuality(next(iter(qualities))) if len(qualities) == 1 else DataQuality.MEDIUM
        result[w_code] = WilayaLatestDemand(
            period_start=latest_key[0],
            period_end=latest_key[1],
            total_mm3=total_mm3,
            unit=CANONICAL_VOLUME_UNIT,
            by_sector=SectorBreakdown(**sector_totals),
            status=status_val,
            quality=quality_val,
        )
    return result


def compute_coverage_pct(supply_mm3: float | None, demand_mm3: float | None) -> float | None:
    """Compute percentage coverage while preserving missing data and guarding zero demand."""
    if supply_mm3 is None or demand_mm3 is None:
        return None
    if demand_mm3 <= 0.0:
        return None
    return round((supply_mm3 / demand_mm3) * 100.0, 2)


class ResourceService:
    """Service orchestrating water-asset queries, observations, and overview metrics."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.resource_repo = ResourceRepository(db)
        self.wilaya_repo = WilayaRepository(db)

    def build_domain_snapshot(
        self,
    ) -> tuple[
        dict[int, AssetRecord],
        list[ServiceShareRecord],
        list[TransferRecord],
        dict[int, Observation],
        dict[int, Observation],
        dict[int, Observation],
    ]:
        """Load unique assets, latest observations, active service shares, and transfers."""
        assets = self.resource_repo.list_assets()
        latest_storage = self.resource_repo.latest_observations_map("storage")
        latest_prod = self.resource_repo.latest_observations_map("production")
        latest_release = self.resource_repo.latest_observations_map("release")

        assets_by_id: dict[int, AssetRecord] = {}
        for asset in assets:
            stor_obs = latest_storage.get(asset.id)
            prod_obs = latest_prod.get(asset.id)
            rel_obs = latest_release.get(asset.id)
            assets_by_id[asset.id] = AssetRecord(
                id=asset.id,
                code=asset.code,
                name=asset.name,
                asset_type=asset.asset_type,
                host_wilaya_code=asset.host_wilaya_code,
                design_capacity_mm3=asset.design_capacity_mm3,
                latest_storage_mm3=stor_obs.value if stor_obs else None,
                latest_production_mm3=prod_obs.value if prod_obs else None,
                latest_release_mm3=rel_obs.value if rel_obs else None,
            )

        links = latest_links_per_asset(self.resource_repo.list_service_links())
        share_records = [
            ServiceShareRecord(
                asset_id=lnk.asset_id,
                wilaya_code=lnk.wilaya_code,
                period_start=lnk.period_start,
                period_end=lnk.period_end,
                service_share=lnk.service_share,
            )
            for lnk in links
        ]

        transfers = latest_transfers(self.resource_repo.list_transfers())
        transfer_records = [
            TransferRecord(
                from_wilaya_code=t.from_wilaya_code,
                to_wilaya_code=t.to_wilaya_code,
                volume_mm3=t.volume_mm3,
                loss_fraction=t.loss_fraction,
            )
            for t in transfers
        ]

        return assets_by_id, share_records, transfer_records, latest_storage, latest_prod, latest_release

    def to_asset_summary(
        self,
        asset: WaterAsset,
        latest_storage: dict[int, Observation],
        latest_prod: dict[int, Observation],
        latest_release: dict[int, Observation],
    ) -> AssetSummary:
        """Convert ORM WaterAsset into an AssetSummary schema."""
        active_links = latest_links_per_asset(list(asset.service_links))
        return AssetSummary(
            id=asset.id,
            code=asset.code,
            name=asset.name,
            asset_type=asset.asset_type,
            host_wilaya_code=asset.host_wilaya_code,
            latitude=asset.latitude,
            longitude=asset.longitude,
            design_capacity_mm3=asset.design_capacity_mm3,
            unit=CANONICAL_VOLUME_UNIT,
            operational_status=asset.operational_status,
            status=DataStatus(asset.status),
            quality=DataQuality(asset.quality),
            source_id=asset.source_id,
            latest_storage_mm3=latest_storage[asset.id].value if asset.id in latest_storage else None,
            latest_production_mm3=latest_prod[asset.id].value if asset.id in latest_prod else None,
            latest_release_mm3=latest_release[asset.id].value if asset.id in latest_release else None,
            reservoir=ReservoirSummary.model_validate(asset.reservoir) if asset.reservoir else None,
            service_shares=[
                ServiceShareSummary(
                    wilaya_code=lnk.wilaya_code,
                    period_start=lnk.period_start,
                    period_end=lnk.period_end,
                    service_share=lnk.service_share,
                    status=DataStatus(lnk.status),
                    quality=DataQuality(lnk.quality),
                )
                for lnk in active_links
            ],
        )

    def list_assets(self, *, wilaya: str | None = None, role: str | None = None) -> AssetListResponse:
        """List assets filtered by optional wilaya and role ('hosted' or 'serves')."""
        clean_wilaya = _validate_wilaya_or_raise(wilaya) if wilaya is not None else None
        if role is not None and role not in VALID_ASSET_ROLES:
            raise ValidationError(
                message="Invalid asset role",
                details=[{"field": "role", "issue": "must be 'hosted' or 'serves'"}],
            )
        if role is not None and clean_wilaya is None:
            raise ValidationError(
                message="Wilaya parameter is required when filtering by role",
                details=[{"field": "wilaya", "issue": "required when role is provided"}],
            )

        assets = self.resource_repo.list_assets(wilaya_code=clean_wilaya, role=role)
        latest_storage = self.resource_repo.latest_observations_map("storage")
        latest_prod = self.resource_repo.latest_observations_map("production")
        latest_release = self.resource_repo.latest_observations_map("release")

        items = [
            self.to_asset_summary(asset, latest_storage, latest_prod, latest_release)
            for asset in assets
        ]
        return AssetListResponse(
            total=len(items),
            wilaya=clean_wilaya,
            role=role,
            items=items,
        )

    def list_observations(
        self,
        *,
        asset_id: int | None = None,
        variable: str | None = None,
    ) -> ObservationListResponse:
        """List observations preserving unit, status, quality, and source provenance."""
        rows = self.resource_repo.list_observations(asset_id=asset_id, variable=variable)
        items = [
            ObservationItem(
                id=row.id,
                asset_id=row.asset_id,
                asset_code=row.asset.code,
                variable=row.variable,
                period_start=row.period_start,
                period_end=row.period_end,
                value=row.value,
                unit=row.unit,
                original_value=row.original_value,
                original_unit=row.original_unit,
                status=DataStatus(row.status),
                quality=DataQuality(row.quality),
                source_id=row.source_id,
                source_name=row.source.name,
                source_note=row.source_note,
            )
            for row in rows
        ]
        return ObservationListResponse(
            total=len(items),
            asset_id=asset_id,
            variable=variable,
            items=items,
        )

    def get_overview(self, *, layer: str = "coverage") -> OverviewResponse:
        """Compute national and 69-wilaya overview metrics without double counting."""
        if layer not in VALID_OVERVIEW_LAYERS:
            raise ValidationError(
                message="Invalid overview layer",
                details=[{"field": "layer", "issue": f"must be one of {sorted(VALID_OVERVIEW_LAYERS)}"}],
            )

        wilayas = self.wilaya_repo.list_ordered()
        assets_by_id, share_records, transfer_records, _, _, _ = self.build_domain_snapshot()
        demands_by_wilaya = latest_demands_by_wilaya(self.resource_repo.list_demands())

        national_summary = aggregate_national_resources(
            list(assets_by_id.values()),
            share_records,
            transfer_records,
        )

        overview_items: list[OverviewWilayaItem] = []
        total_demand = 0.0
        with_data_count = 0
        all_badges: set[str] = set()

        for wilaya in wilayas:
            w_res: WilayaResourceSummary = summarize_wilaya_resources(
                wilaya.code,
                assets_by_id,
                share_records,
                transfer_records,
            )
            demand_info = demands_by_wilaya.get(wilaya.code)
            demand_val = demand_info.total_mm3 if demand_info else None
            if demand_val is not None:
                total_demand += demand_val

            coverage = compute_coverage_pct(w_res.effective_available_supply_mm3, demand_val)
            has_data = any(
                v is not None
                for v in (w_res.hosted_storage_mm3, w_res.served_volume_mm3, demand_val)
            )
            if has_data:
                with_data_count += 1

            badges: list[str] = []
            if demand_info is not None:
                badges.append(demand_info.status.value)
            elif w_res.hosted_asset_count > 0 or w_res.served_asset_count > 0:
                badges.append(DataStatus.SIMULATED.value)
            all_badges.update(badges)

            if layer == "coverage":
                layer_val = coverage
            elif layer == "storage":
                layer_val = w_res.hosted_storage_mm3
            elif layer == "demand":
                layer_val = demand_val
            else:  # assets
                layer_val = float(w_res.hosted_asset_count)

            overview_items.append(
                OverviewWilayaItem(
                    code=wilaya.code,
                    name_en=wilaya.name_en,
                    name_fr=wilaya.name_fr,
                    region=wilaya.region,
                    layer_value=layer_val,
                    coverage_pct=coverage,
                    hosted_storage_mm3=w_res.hosted_storage_mm3,
                    served_volume_mm3=w_res.served_volume_mm3,
                    demand_mm3=demand_val,
                    hosted_asset_count=w_res.hosted_asset_count,
                    served_asset_count=w_res.served_asset_count,
                    status_badges=badges,
                    missing=not has_data,
                )
            )

        national_cov = compute_coverage_pct(
            national_summary.total_served_volume_mm3 if total_demand > 0 else None,
            total_demand if total_demand > 0 else None,
        )

        return OverviewResponse(
            layer=layer,
            unit=CANONICAL_VOLUME_UNIT,
            national=NationalOverviewTotals(
                unique_asset_count=national_summary.unique_asset_count,
                total_hosted_capacity_mm3=national_summary.total_hosted_capacity_mm3,
                total_hosted_storage_mm3=national_summary.total_hosted_storage_mm3,
                total_served_volume_mm3=national_summary.total_served_volume_mm3,
                total_latest_demand_mm3=round(total_demand, 6),
                national_coverage_pct=national_cov,
                total_transfer_gross_mm3=national_summary.total_transfer_gross_mm3,
                total_transfer_loss_mm3=national_summary.total_transfer_loss_mm3,
                wilayas_total=len(wilayas),
                wilayas_with_data=with_data_count,
                wilayas_missing_data=len(wilayas) - with_data_count,
            ),
            status_badges=sorted(all_badges),
            wilayas=overview_items,
        )
