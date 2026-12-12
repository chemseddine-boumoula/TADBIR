"""Application services for wilaya listings, profiles, and GeoJSON layers."""

from pathlib import Path

from sqlalchemy.orm import Session

from app.core.constants import CANONICAL_VOLUME_UNIT, DataQuality, DataStatus, validate_wilaya_code
from app.core.errors import NotFoundError, ValidationError
from app.geo.geojson import WilayaGeoInput, build_wilayas_feature_collection
from app.persistence.repositories import ResourceRepository, WilayaRepository
from app.resources.domain import compute_served_volume, summarize_wilaya_resources
from app.resources.service import (
    VALID_OVERVIEW_LAYERS,
    ResourceService,
    compute_coverage_pct,
    latest_demands_by_wilaya,
    latest_links_per_asset,
    latest_transfers,
)
from app.schemas.geo import GeoFeature, GeoWilayasResponse
from app.schemas.resources import ServedAssetSummary, TransferSummary
from app.schemas.wilaya import (
    WilayaListResponse,
    WilayaProfileResponse,
    WilayaResourceMetrics,
    WilayaSummary,
)

DEFAULT_GEOJSON_PATH = Path("data/wilayas.geojson")


class GeoService:
    """Service providing wilaya metadata, profiles, and GeoJSON map payloads."""

    def __init__(self, db: Session, geojson_path: Path | None = None) -> None:
        self.db = db
        self.wilaya_repo = WilayaRepository(db)
        self.resource_repo = ResourceRepository(db)
        self.resource_service = ResourceService(db)
        self.geojson_path = geojson_path or DEFAULT_GEOJSON_PATH

    def list_wilayas(self) -> WilayaListResponse:
        """Return summary rows for all persisted wilayas."""
        wilayas = self.wilaya_repo.list_ordered()
        assets_by_id, share_records, transfer_records, _, _, _ = (
            self.resource_service.build_domain_snapshot()
        )
        demands_by_wilaya = latest_demands_by_wilaya(self.resource_repo.list_demands())

        items: list[WilayaSummary] = []
        for wilaya in wilayas:
            res = summarize_wilaya_resources(
                wilaya.code,
                assets_by_id,
                share_records,
                transfer_records,
            )
            demand_info = demands_by_wilaya.get(wilaya.code)
            demand_val = demand_info.total_mm3 if demand_info else None
            coverage = compute_coverage_pct(res.effective_available_supply_mm3, demand_val)
            badges: list[str] = []
            if demand_info is not None:
                badges.append(demand_info.status.value)
            elif res.hosted_asset_count > 0 or res.served_asset_count > 0:
                badges.append(DataStatus.SIMULATED.value)

            has_data = any(
                v is not None for v in (res.hosted_storage_mm3, res.served_volume_mm3, demand_val)
            )
            items.append(
                WilayaSummary(
                    code=wilaya.code,
                    name_en=wilaya.name_en,
                    name_fr=wilaya.name_fr,
                    region=wilaya.region,
                    hosted_asset_count=res.hosted_asset_count,
                    served_asset_count=res.served_asset_count,
                    hosted_capacity_mm3=res.hosted_capacity_mm3,
                    hosted_storage_mm3=res.hosted_storage_mm3,
                    served_volume_mm3=res.served_volume_mm3,
                    latest_demand_mm3=demand_val,
                    coverage_pct=coverage,
                    status_badges=badges,
                    data_available=has_data,
                )
            )

        return WilayaListResponse(total=len(items), items=items)

    def get_wilaya_profile(self, code: str) -> WilayaProfileResponse:
        """Return full water-resource profile for a single wilaya ('01'-'69')."""
        try:
            clean_code = validate_wilaya_code(code)
        except ValueError as exc:
            raise ValidationError(
                message="Invalid wilaya code",
                details=[{"field": "code", "issue": str(exc)}],
            ) from exc

        wilaya = self.wilaya_repo.get_by_code(clean_code)
        if wilaya is None:
            raise NotFoundError(
                message=f"Wilaya {clean_code} not found",
                details=[{"field": "code", "issue": "wilaya not loaded in database"}],
            )

        assets_by_id, share_records, transfer_records, latest_storage, latest_prod, latest_release = (
            self.resource_service.build_domain_snapshot()
        )
        res = summarize_wilaya_resources(clean_code, assets_by_id, share_records, transfer_records)

        demands_by_wilaya = latest_demands_by_wilaya(self.resource_repo.list_demands(wilaya_code=clean_code))
        latest_demand = demands_by_wilaya.get(clean_code)
        demand_val = latest_demand.total_mm3 if latest_demand else None
        coverage = compute_coverage_pct(res.effective_available_supply_mm3, demand_val)

        hosted_orm = self.resource_repo.list_assets(wilaya_code=clean_code, role="hosted")
        hosted_assets = [
            self.resource_service.to_asset_summary(a, latest_storage, latest_prod, latest_release)
            for a in hosted_orm
        ]

        served_orm = {a.id: a for a in self.resource_repo.list_assets(wilaya_code=clean_code, role="serves")}
        active_links = latest_links_per_asset(self.resource_repo.list_service_links())
        served_assets: list[ServedAssetSummary] = []
        badges: set[str] = set()

        for lnk in active_links:
            if lnk.wilaya_code != clean_code:
                continue
            orm_asset = served_orm.get(lnk.asset_id)
            rec_asset = assets_by_id.get(lnk.asset_id)
            if orm_asset is None or rec_asset is None:
                continue
            supply_basis = (
                rec_asset.latest_production_mm3
                if rec_asset.latest_production_mm3 is not None
                else (
                    rec_asset.latest_release_mm3
                    if rec_asset.latest_release_mm3 is not None
                    else rec_asset.latest_storage_mm3
                )
            )
            served_vol = compute_served_volume(supply_basis, lnk.service_share)
            badges.add(lnk.status)
            served_assets.append(
                ServedAssetSummary(
                    asset_id=orm_asset.id,
                    code=orm_asset.code,
                    name=orm_asset.name,
                    asset_type=orm_asset.asset_type,
                    host_wilaya_code=orm_asset.host_wilaya_code,
                    service_share=lnk.service_share,
                    served_volume_mm3=served_vol,
                    unit=CANONICAL_VOLUME_UNIT,
                    status=DataStatus(lnk.status),
                    quality=DataQuality(lnk.quality),
                )
            )

        for a in hosted_assets:
            badges.add(a.status.value)
        if latest_demand is not None:
            badges.add(latest_demand.status.value)

        transfers_orm = latest_transfers(self.resource_repo.list_transfers(wilaya_code=clean_code))
        transfers = [
            TransferSummary(
                id=t.id,
                code=t.code,
                name=t.name,
                from_wilaya_code=t.from_wilaya_code,
                to_wilaya_code=t.to_wilaya_code,
                period_start=t.period_start,
                period_end=t.period_end,
                volume_mm3=t.volume_mm3,
                unit=t.unit,
                loss_fraction=t.loss_fraction,
                status=DataStatus(t.status),
                quality=DataQuality(t.quality),
                source_id=t.source_id,
            )
            for t in transfers_orm
        ]

        return WilayaProfileResponse(
            code=wilaya.code,
            name_en=wilaya.name_en,
            name_fr=wilaya.name_fr,
            name_ar=wilaya.name_ar,
            region=wilaya.region,
            area_km2=wilaya.area_km2,
            population=wilaya.population,
            centroid_lat=wilaya.centroid_lat,
            centroid_lon=wilaya.centroid_lon,
            geometry_status=wilaya.geometry_status,
            resources=WilayaResourceMetrics(
                hosted_asset_count=res.hosted_asset_count,
                served_asset_count=res.served_asset_count,
                hosted_capacity_mm3=res.hosted_capacity_mm3,
                hosted_storage_mm3=res.hosted_storage_mm3,
                served_volume_mm3=res.served_volume_mm3,
                transfer_in_mm3=res.transfer_in_mm3,
                transfer_out_mm3=res.transfer_out_mm3,
                net_transfer_mm3=res.net_transfer_mm3,
                effective_available_supply_mm3=res.effective_available_supply_mm3,
                unit=CANONICAL_VOLUME_UNIT,
            ),
            latest_demand=latest_demand,
            coverage_pct=coverage,
            hosted_assets=hosted_assets,
            served_assets=served_assets,
            transfers=transfers,
            status_badges=sorted(badges),
        )

    def get_wilayas_geojson(self, *, layer: str = "coverage") -> GeoWilayasResponse:
        """Return GeoJSON FeatureCollection for all 69 wilayas enriched with overview metrics."""
        if layer not in VALID_OVERVIEW_LAYERS:
            raise ValidationError(
                message="Invalid geo layer",
                details=[{"field": "layer", "issue": f"must be one of {sorted(VALID_OVERVIEW_LAYERS)}"}],
            )

        wilayas_by_code = {w.code: w for w in self.wilaya_repo.list_ordered()}
        overview = self.resource_service.get_overview(layer=layer)

        geo_inputs: list[WilayaGeoInput] = []
        for item in overview.wilayas:
            w = wilayas_by_code[item.code]
            geo_inputs.append(
                WilayaGeoInput(
                    code=w.code,
                    name_en=w.name_en,
                    name_fr=w.name_fr,
                    region=w.region,
                    centroid_lat=w.centroid_lat,
                    centroid_lon=w.centroid_lon,
                    geometry_status=w.geometry_status,
                    metrics={
                        "layer": layer,
                        "layer_value": item.layer_value,
                        "coverage_pct": item.coverage_pct,
                        "hosted_storage_mm3": item.hosted_storage_mm3,
                        "served_volume_mm3": item.served_volume_mm3,
                        "demand_mm3": item.demand_mm3,
                        "status_badges": item.status_badges,
                        "missing": item.missing,
                    },
                )
            )

        fc = build_wilayas_feature_collection(geo_inputs, geojson_path=self.geojson_path)
        return GeoWilayasResponse(
            layer=layer,
            is_placeholder=bool(fc["is_placeholder"]),
            placeholder_note=fc["placeholder_note"],
            features=[GeoFeature(**feat) for feat in fc["features"]],
        )
