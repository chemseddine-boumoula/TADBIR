"""Idempotent simulated demo seed loader for TADBIR.

All numeric values seeded by this module are synthetic demonstration values
strictly tagged with status='SIMULATED' and provenance source 'tadbir_demo_sim_v1'.
"""

import calendar
import math
from datetime import date

from sqlalchemy.orm import Session

from app.core.constants import CANONICAL_VOLUME_UNIT, DataQuality, DataStatus, Sector
from app.geo.wilayas_catalog import WILAYAS_CATALOG
from app.persistence.models import (
    AssetCatchment,
    AssetServiceLink,
    Catchment,
    Observation,
    Reservoir,
    SectorDemand,
    ServiceArea,
    Transfer,
    WaterAsset,
    Wilaya,
)
from app.persistence.repositories import SourceRepository, WilayaRepository
from app.resources.domain import ServiceShareRecord, validate_asset_period_shares

DEMO_SOURCE_CODE = "tadbir_demo_sim_v1"

# Simulated demo assets (capacity/production in Mm3)
_DEMO_ASSETS: tuple[dict[str, object], ...] = (
    {
        "code": "AST-SIM-01",
        "name": "Boumerdes Regional Reservoir (Sim)",
        "asset_type": "reservoir",
        "host": "35",
        "lat": 36.65,
        "lon": 3.43,
        "capacity": 142.0,
        "dead_storage": 12.0,
        "initial_storage": 96.0,
        "monthly_base_supply": 14.5,
        "catchment": ("CAT-ISSER", "Isser Basin (Sim)", "Isser"),
        "shares": [("16", 0.65), ("35", 0.25), ("09", 0.10)],
    },
    {
        "code": "AST-SIM-02",
        "name": "Tizi Ouzou Highland Reservoir (Sim)",
        "asset_type": "reservoir",
        "host": "15",
        "lat": 36.68,
        "lon": 4.10,
        "capacity": 175.0,
        "dead_storage": 15.0,
        "initial_storage": 124.0,
        "monthly_base_supply": 16.0,
        "catchment": ("CAT-SEBAOU", "Sebaou Basin (Sim)", "Sebaou"),
        "shares": [("15", 0.55), ("16", 0.30), ("10", 0.15)],
    },
    {
        "code": "AST-SIM-03",
        "name": "Algiers Coastal Desalination Unit (Sim)",
        "asset_type": "desalination",
        "host": "16",
        "lat": 36.77,
        "lon": 3.22,
        "capacity": 18.0,
        "dead_storage": 0.0,
        "initial_storage": None,
        "monthly_base_supply": 15.0,
        "catchment": None,
        "shares": [("16", 0.80), ("42", 0.20)],
    },
    {
        "code": "AST-SIM-04",
        "name": "Mila Eastern Storage Complex (Sim)",
        "asset_type": "reservoir",
        "host": "43",
        "lat": 36.52,
        "lon": 6.28,
        "capacity": 320.0,
        "dead_storage": 28.0,
        "initial_storage": 235.0,
        "monthly_base_supply": 22.0,
        "catchment": ("CAT-KEBIR-RHUMEL", "Kebir-Rhumel Basin (Sim)", "Kebir-Rhumel"),
        "shares": [("43", 0.35), ("25", 0.45), ("19", 0.20)],
    },
    {
        "code": "AST-SIM-05",
        "name": "Oran Western Desalination & Storage (Sim)",
        "asset_type": "desalination",
        "host": "31",
        "lat": 35.74,
        "lon": -0.52,
        "capacity": 20.0,
        "dead_storage": 0.0,
        "initial_storage": None,
        "monthly_base_supply": 14.0,
        "catchment": None,
        "shares": [("31", 0.70), ("46", 0.30)],
    },
    {
        "code": "AST-SIM-06",
        "name": "Chlef Valley Reservoir (Sim)",
        "asset_type": "reservoir",
        "host": "02",
        "lat": 36.12,
        "lon": 1.38,
        "capacity": 160.0,
        "dead_storage": 14.0,
        "initial_storage": 98.0,
        "monthly_base_supply": 13.5,
        "catchment": ("CAT-CHELIFF", "Cheliff Basin (Sim)", "Cheliff"),
        "shares": [("02", 0.75), ("44", 0.25)],
    },
    {
        "code": "AST-SIM-07",
        "name": "Tlemcen Tafna Reservoir (Sim)",
        "asset_type": "reservoir",
        "host": "13",
        "lat": 34.86,
        "lon": -1.35,
        "capacity": 110.0,
        "dead_storage": 9.0,
        "initial_storage": 68.0,
        "monthly_base_supply": 9.5,
        "catchment": ("CAT-TAFNA", "Tafna Basin (Sim)", "Tafna"),
        "shares": [("13", 1.00)],
    },
    {
        "code": "AST-SIM-08",
        "name": "Annaba Seybouse Reservoir (Sim)",
        "asset_type": "reservoir",
        "host": "23",
        "lat": 36.84,
        "lon": 7.72,
        "capacity": 130.0,
        "dead_storage": 10.0,
        "initial_storage": 92.0,
        "monthly_base_supply": 11.0,
        "catchment": ("CAT-SEYBOUSE", "Seybouse Basin (Sim)", "Seybouse"),
        "shares": [("23", 0.70), ("36", 0.30)],
    },
    {
        "code": "AST-SIM-09",
        "name": "Bejaia Soummam Reservoir (Sim)",
        "asset_type": "reservoir",
        "host": "06",
        "lat": 36.69,
        "lon": 4.98,
        "capacity": 95.0,
        "dead_storage": 8.0,
        "initial_storage": 66.0,
        "monthly_base_supply": 8.2,
        "catchment": ("CAT-SOUMMAM", "Soummam Basin (Sim)", "Soummam"),
        "shares": [("06", 1.00)],
    },
    {
        "code": "AST-SIM-10",
        "name": "Ouargla Saharan Wellfield (Sim)",
        "asset_type": "wellfield",
        "host": "30",
        "lat": 31.95,
        "lon": 5.34,
        "capacity": 16.0,
        "dead_storage": 0.0,
        "initial_storage": None,
        "monthly_base_supply": 11.5,
        "catchment": None,
        "shares": [("30", 0.65), ("55", 0.35)],
    },
    {
        "code": "AST-SIM-11",
        "name": "Biskra Ziban Wellfield (Sim)",
        "asset_type": "wellfield",
        "host": "07",
        "lat": 34.84,
        "lon": 5.71,
        "capacity": 14.0,
        "dead_storage": 0.0,
        "initial_storage": None,
        "monthly_base_supply": 10.0,
        "catchment": None,
        "shares": [("07", 0.80), ("51", 0.20)],
    },
    {
        "code": "AST-SIM-12",
        "name": "Adrar Touat Aquifer Field (Sim)",
        "asset_type": "wellfield",
        "host": "01",
        "lat": 27.89,
        "lon": -0.28,
        "capacity": 11.0,
        "dead_storage": 0.0,
        "initial_storage": None,
        "monthly_base_supply": 8.0,
        "catchment": None,
        "shares": [("01", 0.75), ("49", 0.25)],
    },
    {
        "code": "AST-SIM-13",
        "name": "Tamanrasset Hoggar Wellfield (Sim)",
        "asset_type": "wellfield",
        "host": "11",
        "lat": 22.80,
        "lon": 5.51,
        "capacity": 7.0,
        "dead_storage": 0.0,
        "initial_storage": None,
        "monthly_base_supply": 4.2,
        "catchment": None,
        "shares": [("11", 1.00)],
    },
)

# Simulated monthly baseline sector demands (Mm3/month before seasonal curve)
_DEMO_WILAYA_DEMAND_BASE: dict[str, tuple[float, float, float]] = {
    # code: (industry, services, agriculture)
    "01": (0.8, 2.2, 6.2),
    "02": (1.6, 4.1, 8.5),
    "06": (1.9, 3.8, 3.4),
    "07": (1.1, 3.5, 7.6),
    "09": (2.2, 4.4, 3.8),
    "10": (1.0, 2.4, 3.1),
    "11": (0.5, 2.1, 1.8),
    "13": (1.5, 3.6, 5.2),
    "15": (1.8, 4.5, 3.6),
    "16": (5.8, 16.5, 2.4),
    "19": (2.4, 5.2, 4.8),
    "23": (2.8, 3.9, 2.9),
    "25": (2.1, 5.1, 3.2),
    "30": (1.7, 3.3, 4.5),
    "31": (3.4, 7.8, 3.5),
    "35": (1.5, 3.4, 3.9),
    "36": (0.7, 1.8, 2.6),
    "42": (1.0, 2.9, 2.8),
    "43": (0.9, 2.5, 4.0),
    "44": (0.8, 2.3, 4.4),
    "46": (0.9, 2.0, 2.7),
    "49": (0.3, 1.1, 2.0),
    "51": (0.4, 1.2, 2.1),
    "55": (0.7, 1.9, 2.2),
}


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def seed_wilayas(db: Session) -> int:
    """Ensure all 69 Algerian wilayas exist in the database."""
    repo = WilayaRepository(db)
    inserted = 0
    for spec in WILAYAS_CATALOG:
        if repo.get_by_code(spec.code) is None:
            db.add(
                Wilaya(
                    code=spec.code,
                    name_en=spec.name_en,
                    name_fr=spec.name_fr,
                    region=spec.region,
                    centroid_lat=spec.centroid_lat,
                    centroid_lon=spec.centroid_lon,
                    geometry_status="placeholder",
                )
            )
            inserted += 1
    db.flush()
    return inserted


def seed_database(db: Session, year: int = 2024) -> dict[str, int]:
    """Populate the database idempotently with 69 wilayas and SIMULATED demo data."""
    wilayas_inserted = seed_wilayas(db)

    source_repo = SourceRepository(db)
    demo_source = source_repo.get_or_create(
        code=DEMO_SOURCE_CODE,
        name="TADBIR Simulated Demo Dataset",
        source_type="seed",
        organization="TADBIR Platform",
        description="Synthetic demo data. Every numerical record is tagged SIMULATED.",
    )

    if db.query(WaterAsset).count() > 0:
        db.commit()
        return {"wilayas_inserted": wilayas_inserted, "assets_inserted": 0}

    period_start_year = date(year, 1, 1)
    period_end_year = date(year, 12, 31)

    service_areas_by_wilaya: dict[str, ServiceArea] = {}
    for spec in WILAYAS_CATALOG:
        sa = ServiceArea(
            code=f"SA-{spec.code}",
            name=f"{spec.name_en} Service Zone",
            wilaya_code=spec.code,
        )
        db.add(sa)
        service_areas_by_wilaya[spec.code] = sa
    db.flush()

    catchments_by_code: dict[str, Catchment] = {}
    share_records_to_validate: list[ServiceShareRecord] = []
    assets_inserted = 0

    for item in _DEMO_ASSETS:
        asset = WaterAsset(
            code=str(item["code"]),
            name=str(item["name"]),
            asset_type=str(item["asset_type"]),
            host_wilaya_code=str(item["host"]),
            latitude=float(item["lat"]),  # type: ignore[arg-type]
            longitude=float(item["lon"]),  # type: ignore[arg-type]
            design_capacity_mm3=float(item["capacity"]),  # type: ignore[arg-type]
            operational_status="active",
            status=DataStatus.SIMULATED.value,
            quality=DataQuality.MEDIUM.value,
            source_id=demo_source.id,
        )
        db.add(asset)
        db.flush()
        assets_inserted += 1

        if item["asset_type"] == "reservoir":
            cap = float(item["capacity"])  # type: ignore[arg-type]
            dead = float(item["dead_storage"])  # type: ignore[arg-type]
            init_stor = float(item["initial_storage"])  # type: ignore[arg-type]
            db.add(
                Reservoir(
                    asset_id=asset.id,
                    total_capacity_mm3=cap,
                    dead_storage_mm3=dead,
                    usable_capacity_mm3=cap - dead,
                    initial_storage_mm3=init_stor,
                    evaporation_rate_monthly=0.015,
                )
            )

        catchment_tuple = item["catchment"]
        if catchment_tuple is not None:
            cat_code, cat_name, basin_name = catchment_tuple  # type: ignore[misc]
            cat = catchments_by_code.get(cat_code)
            if cat is None:
                cat = Catchment(code=cat_code, name=cat_name, basin_name=basin_name)
                db.add(cat)
                db.flush()
                catchments_by_code[cat_code] = cat
            db.add(AssetCatchment(asset_id=asset.id, catchment_id=cat.id, contribution_share=1.0))

        shares: list[tuple[str, float]] = item["shares"]  # type: ignore[assignment]
        for w_code, share in shares:
            db.add(
                AssetServiceLink(
                    asset_id=asset.id,
                    service_area_id=service_areas_by_wilaya[w_code].id,
                    wilaya_code=w_code,
                    period_start=period_start_year,
                    period_end=period_end_year,
                    service_share=share,
                    status=DataStatus.SIMULATED.value,
                    quality=DataQuality.MEDIUM.value,
                    source_id=demo_source.id,
                )
            )
            share_records_to_validate.append(
                ServiceShareRecord(
                    asset_id=asset.id,
                    wilaya_code=w_code,
                    period_start=period_start_year,
                    period_end=period_end_year,
                    service_share=share,
                )
            )

        # Monthly SIMULATED observations for 12 months
        base_supply = float(item["monthly_base_supply"])  # type: ignore[arg-type]
        is_reservoir = item["asset_type"] == "reservoir"
        running_storage = float(item["initial_storage"]) if is_reservoir else 0.0  # type: ignore[arg-type]
        cap = float(item["capacity"])  # type: ignore[arg-type]
        dead = float(item["dead_storage"])  # type: ignore[arg-type]

        for month in range(1, 13):
            p_start, p_end = _month_bounds(year, month)
            seasonal_hydro = 1.0 + 0.35 * math.cos((month - 2) * math.pi / 6.0)
            seasonal_demand = 1.0 + 0.20 * math.sin((month - 4) * math.pi / 6.0)

            if is_reservoir:
                inflow = round(base_supply * seasonal_hydro, 3)
                release = round(base_supply * seasonal_demand, 3)
                evap = round(running_storage * 0.015, 3)
                running_storage = round(
                    max(dead, min(cap, running_storage + inflow - release - evap)),
                    3,
                )
                obs_pairs = [
                    ("inflow", inflow),
                    ("release", release),
                    ("storage", running_storage),
                ]
            else:
                production = round(base_supply * (0.95 + 0.05 * seasonal_demand), 3)
                obs_pairs = [("production", production)]

            for variable, val in obs_pairs:
                db.add(
                    Observation(
                        asset_id=asset.id,
                        variable=variable,
                        period_start=p_start,
                        period_end=p_end,
                        value=val,
                        unit=CANONICAL_VOLUME_UNIT,
                        status=DataStatus.SIMULATED.value,
                        quality=DataQuality.MEDIUM.value,
                        source_id=demo_source.id,
                        source_note="SIMULATED demo time series",
                    )
                )

    validate_asset_period_shares(share_records_to_validate)

    # Inter-wilaya transfers for latest month & annual sample
    transfer_defs = [
        ("TRF-SIM-35-16", "Boumerdes to Algiers Bulk Transfer (Sim)", "35", "16", 4.5, 0.05),
        ("TRF-SIM-15-16", "Tizi Ouzou to Algiers Transfer (Sim)", "15", "16", 3.2, 0.04),
        ("TRF-SIM-43-25", "Mila to Constantine Transfer (Sim)", "43", "25", 5.0, 0.05),
        ("TRF-SIM-30-55", "Ouargla to Touggourt Transfer (Sim)", "30", "55", 1.8, 0.03),
    ]
    dec_start, dec_end = _month_bounds(year, 12)
    for code, name, from_w, to_w, vol, loss in transfer_defs:
        db.add(
            Transfer(
                code=code,
                name=name,
                from_wilaya_code=from_w,
                to_wilaya_code=to_w,
                period_start=dec_start,
                period_end=dec_end,
                volume_mm3=vol,
                unit=CANONICAL_VOLUME_UNIT,
                loss_fraction=loss,
                status=DataStatus.SIMULATED.value,
                quality=DataQuality.MEDIUM.value,
                source_id=demo_source.id,
            )
        )

    # Monthly SIMULATED sector demands across the 24 covered wilayas
    for w_code, (ind_base, srv_base, agr_base) in _DEMO_WILAYA_DEMAND_BASE.items():
        for month in range(1, 13):
            p_start, p_end = _month_bounds(year, month)
            agr_factor = 1.0 + 0.40 * max(0.0, math.sin((month - 3) * math.pi / 6.0))
            srv_factor = 1.0 + 0.12 * max(0.0, math.sin((month - 4) * math.pi / 6.0))
            ind_factor = 1.0 + 0.05 * math.cos(month * math.pi / 6.0)

            sector_vals = (
                (Sector.INDUSTRY.value, round(ind_base * ind_factor, 3)),
                (Sector.SERVICES.value, round(srv_base * srv_factor, 3)),
                (Sector.AGRICULTURE.value, round(agr_base * agr_factor, 3)),
            )
            for sector_name, val in sector_vals:
                db.add(
                    SectorDemand(
                        wilaya_code=w_code,
                        sector=sector_name,
                        period_start=p_start,
                        period_end=p_end,
                        value=val,
                        unit=CANONICAL_VOLUME_UNIT,
                        status=DataStatus.SIMULATED.value,
                        quality=DataQuality.MEDIUM.value,
                        source_id=demo_source.id,
                        source_note="SIMULATED demo demand",
                    )
                )

    db.commit()
    return {"wilayas_inserted": wilayas_inserted, "assets_inserted": assets_inserted}


def seed_if_empty(db: Session) -> dict[str, int]:
    """Seed the database only if no wilayas exist yet."""
    if WilayaRepository(db).count() > 0:
        return {"wilayas_inserted": 0, "assets_inserted": 0}
    return seed_database(db)
