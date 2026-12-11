"""Normalized SQLAlchemy 2.x ORM models for the TADBIR domain."""

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import CANONICAL_VOLUME_UNIT, DataQuality, DataStatus
from app.persistence.session import Base


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Wilaya(Base):
    """Algerian administrative wilaya ('01' to '69')."""

    __tablename__ = "wilayas"
    __table_args__ = (
        CheckConstraint("length(code) = 2", name="wilaya_code_len"),
    )

    code: Mapped[str] = mapped_column(String(2), primary_key=True)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_fr: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ar: Mapped[str | None] = mapped_column(String(120), nullable=True)
    region: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    area_km2: Mapped[float | None] = mapped_column(Float, nullable=True)
    population: Mapped[int | None] = mapped_column(Integer, nullable=True)
    centroid_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    centroid_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    geometry_status: Mapped[str] = mapped_column(String(32), default="placeholder", nullable=False)

    hosted_assets: Mapped[list["WaterAsset"]] = relationship(
        back_populates="host_wilaya",
        cascade="all, delete-orphan",
    )
    service_areas: Mapped[list["ServiceArea"]] = relationship(
        back_populates="wilaya",
        cascade="all, delete-orphan",
    )
    service_links: Mapped[list["AssetServiceLink"]] = relationship(
        back_populates="wilaya",
    )
    demands: Mapped[list["SectorDemand"]] = relationship(
        back_populates="wilaya",
    )
    decisions: Mapped[list["Decision"]] = relationship(
        back_populates="wilaya",
    )


class Source(Base):
    """Provenance record identifying where measurements or datasets originate."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    organization: Mapped[str | None] = mapped_column(String(160), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class DatasetFile(Base):
    """Metadata for an uploaded CSV dataset staged prior to explicit import."""

    __tablename__ = "dataset_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    encoding: Mapped[str] = mapped_column(String(40), default="utf-8", nullable=False)
    delimiter: Mapped[str] = mapped_column(String(8), default=",", nullable=False)
    upload_status: Mapped[str] = mapped_column(String(32), default="UPLOADED", nullable=False, index=True)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    valid_row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    source: Mapped["Source"] = relationship()
    staging_rows: Mapped[list["DatasetStagingRow"]] = relationship(
        back_populates="dataset_file",
        cascade="all, delete-orphan",
    )
    column_mappings: Mapped[list["DatasetColumnMapping"]] = relationship(
        back_populates="dataset_file",
        cascade="all, delete-orphan",
    )


class DatasetColumnMapping(Base):
    """Explicit column mapping from an uploaded CSV header to a canonical field."""

    __tablename__ = "dataset_column_mappings"
    __table_args__ = (
        UniqueConstraint("dataset_file_id", "canonical_field", name="uq_dataset_mapping_field"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_file_id: Mapped[int] = mapped_column(
        ForeignKey("dataset_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    canonical_field: Mapped[str] = mapped_column(String(64), nullable=False)
    source_column: Mapped[str] = mapped_column(String(128), nullable=False)

    dataset_file: Mapped["DatasetFile"] = relationship(back_populates="column_mappings")


class DatasetStagingRow(Base):
    """Validated/staged CSV row before explicit confirmation into domain tables."""

    __tablename__ = "dataset_staging_rows"
    __table_args__ = (
        Index("ix_staging_dataset_row", "dataset_file_id", "row_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_file_id: Mapped[int] = mapped_column(
        ForeignKey("dataset_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    wilaya_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    period_raw: Mapped[str | None] = mapped_column(String(32), nullable=True)
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    variable: Mapped[str | None] = mapped_column(String(64), nullable=True)
    original_variable: Mapped[str | None] = mapped_column(String(64), nullable=True)
    value_canonical: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit_canonical: Mapped[str] = mapped_column(String(16), default=CANONICAL_VOLUME_UNIT, nullable=False)
    original_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    original_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    asset_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    validation_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_imported: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    dataset_file: Mapped["DatasetFile"] = relationship(back_populates="staging_rows")


class WaterAsset(Base):
    """Physical water infrastructure asset hosted in a single wilaya."""

    __tablename__ = "water_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    host_wilaya_code: Mapped[str] = mapped_column(
        ForeignKey("wilayas.code", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    design_capacity_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    operational_status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=DataStatus.SIMULATED.value, nullable=False)
    quality: Mapped[str] = mapped_column(String(32), default=DataQuality.UNKNOWN.value, nullable=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False)

    host_wilaya: Mapped["Wilaya"] = relationship(back_populates="hosted_assets")
    source: Mapped["Source"] = relationship()
    reservoir: Mapped["Reservoir | None"] = relationship(
        back_populates="asset",
        uselist=False,
        cascade="all, delete-orphan",
    )
    catchment_links: Mapped[list["AssetCatchment"]] = relationship(
        back_populates="asset",
        cascade="all, delete-orphan",
    )
    service_links: Mapped[list["AssetServiceLink"]] = relationship(
        back_populates="asset",
        cascade="all, delete-orphan",
    )
    observations: Mapped[list["Observation"]] = relationship(
        back_populates="asset",
        cascade="all, delete-orphan",
    )


class Reservoir(Base):
    """Reservoir-specific storage characteristics for a WaterAsset."""

    __tablename__ = "reservoirs"
    __table_args__ = (
        CheckConstraint("total_capacity_mm3 >= 0", name="res_total_cap_nonneg"),
        CheckConstraint("dead_storage_mm3 >= 0", name="res_dead_storage_nonneg"),
        CheckConstraint("usable_capacity_mm3 >= 0", name="res_usable_cap_nonneg"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[int] = mapped_column(
        ForeignKey("water_assets.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    total_capacity_mm3: Mapped[float] = mapped_column(Float, nullable=False)
    dead_storage_mm3: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    usable_capacity_mm3: Mapped[float] = mapped_column(Float, nullable=False)
    initial_storage_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    evaporation_rate_monthly: Mapped[float | None] = mapped_column(Float, nullable=True)

    asset: Mapped["WaterAsset"] = relationship(back_populates="reservoir")


class Catchment(Base):
    """Hydrological catchment or watershed basin."""

    __tablename__ = "catchments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    basin_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    area_km2: Mapped[float | None] = mapped_column(Float, nullable=True)

    asset_links: Mapped[list["AssetCatchment"]] = relationship(
        back_populates="catchment",
        cascade="all, delete-orphan",
    )


class AssetCatchment(Base):
    """Many-to-many link between water assets and hydrological catchments."""

    __tablename__ = "asset_catchments"
    __table_args__ = (
        UniqueConstraint("asset_id", "catchment_id", name="uq_asset_catchment"),
        CheckConstraint(
            "contribution_share >= 0.0 AND contribution_share <= 1.0",
            name="catchment_share_range",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("water_assets.id", ondelete="CASCADE"), nullable=False)
    catchment_id: Mapped[int] = mapped_column(ForeignKey("catchments.id", ondelete="CASCADE"), nullable=False)
    contribution_share: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    asset: Mapped["WaterAsset"] = relationship(back_populates="catchment_links")
    catchment: Mapped["Catchment"] = relationship(back_populates="asset_links")


class ServiceArea(Base):
    """Geographic demand service zone within a wilaya."""

    __tablename__ = "service_areas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    wilaya_code: Mapped[str] = mapped_column(
        ForeignKey("wilayas.code", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    population_served: Mapped[int | None] = mapped_column(Integer, nullable=True)

    wilaya: Mapped["Wilaya"] = relationship(back_populates="service_areas")
    asset_links: Mapped[list["AssetServiceLink"]] = relationship(
        back_populates="service_area",
        cascade="all, delete-orphan",
    )


class AssetServiceLink(Base):
    """Time-bounded allocation share of a WaterAsset serving a ServiceArea/Wilaya."""

    __tablename__ = "asset_service_links"
    __table_args__ = (
        UniqueConstraint(
            "asset_id",
            "service_area_id",
            "period_start",
            "period_end",
            name="uq_asset_service_period",
        ),
        CheckConstraint("service_share >= 0.0 AND service_share <= 1.0", name="service_share_range"),
        Index("ix_asset_service_wilaya_period", "wilaya_code", "period_start", "period_end"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("water_assets.id", ondelete="CASCADE"), nullable=False)
    service_area_id: Mapped[int] = mapped_column(
        ForeignKey("service_areas.id", ondelete="CASCADE"),
        nullable=False,
    )
    wilaya_code: Mapped[str] = mapped_column(
        ForeignKey("wilayas.code", ondelete="RESTRICT"),
        nullable=False,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    service_share: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=DataStatus.SIMULATED.value, nullable=False)
    quality: Mapped[str] = mapped_column(String(32), default=DataQuality.UNKNOWN.value, nullable=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False)

    asset: Mapped["WaterAsset"] = relationship(back_populates="service_links")
    service_area: Mapped["ServiceArea"] = relationship(back_populates="asset_links")
    wilaya: Mapped["Wilaya"] = relationship(back_populates="service_links")
    source: Mapped["Source"] = relationship()


class Transfer(Base):
    """Inter-wilaya water transfer subtracted from source and added to destination."""

    __tablename__ = "transfers"
    __table_args__ = (
        CheckConstraint("volume_mm3 >= 0.0", name="transfer_vol_nonneg"),
        CheckConstraint("loss_fraction >= 0.0 AND loss_fraction <= 1.0", name="transfer_loss_range"),
        CheckConstraint("from_wilaya_code != to_wilaya_code", name="transfer_distinct_wilayas"),
        Index("ix_transfer_period", "period_start", "period_end"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    from_wilaya_code: Mapped[str] = mapped_column(
        ForeignKey("wilayas.code", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    to_wilaya_code: Mapped[str] = mapped_column(
        ForeignKey("wilayas.code", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("water_assets.id", ondelete="SET NULL"),
        nullable=True,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    volume_mm3: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), default=CANONICAL_VOLUME_UNIT, nullable=False)
    loss_fraction: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=DataStatus.SIMULATED.value, nullable=False)
    quality: Mapped[str] = mapped_column(String(32), default=DataQuality.UNKNOWN.value, nullable=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False)

    from_wilaya: Mapped["Wilaya"] = relationship(foreign_keys=[from_wilaya_code])
    to_wilaya: Mapped["Wilaya"] = relationship(foreign_keys=[to_wilaya_code])
    asset: Mapped["WaterAsset | None"] = relationship()
    source: Mapped["Source"] = relationship()


class Observation(Base):
    """Monthly hydrological or operational measurement for a WaterAsset."""

    __tablename__ = "observations"
    __table_args__ = (
        Index("ix_observation_asset_var_period", "asset_id", "variable", "period_start"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[int] = mapped_column(
        ForeignKey("water_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    variable: Mapped[str] = mapped_column(String(64), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), default=CANONICAL_VOLUME_UNIT, nullable=False)
    original_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    original_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default=DataStatus.SIMULATED.value, nullable=False)
    quality: Mapped[str] = mapped_column(String(32), default=DataQuality.UNKNOWN.value, nullable=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False)
    dataset_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("dataset_files.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    asset: Mapped["WaterAsset"] = relationship(back_populates="observations")
    source: Mapped["Source"] = relationship()
    dataset_file: Mapped["DatasetFile | None"] = relationship()


class SectorDemand(Base):
    """Monthly water demand by wilaya and canonical sector (industry, services, agriculture)."""

    __tablename__ = "sector_demands"
    __table_args__ = (
        CheckConstraint("value >= 0.0", name="demand_value_nonneg"),
        CheckConstraint("sector IN ('industry', 'services', 'agriculture')", name="demand_valid_sector"),
        Index("ix_demand_wilaya_sector_period", "wilaya_code", "sector", "period_start"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wilaya_code: Mapped[str] = mapped_column(
        ForeignKey("wilayas.code", ondelete="RESTRICT"),
        nullable=False,
    )
    sector: Mapped[str] = mapped_column(String(32), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), default=CANONICAL_VOLUME_UNIT, nullable=False)
    original_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    original_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    original_sector: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default=DataStatus.SIMULATED.value, nullable=False)
    quality: Mapped[str] = mapped_column(String(32), default=DataQuality.UNKNOWN.value, nullable=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False)
    dataset_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("dataset_files.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    wilaya: Mapped["Wilaya"] = relationship(back_populates="demands")
    source: Mapped["Source"] = relationship()
    dataset_file: Mapped["DatasetFile | None"] = relationship()


class Scenario(Base):
    """What-if water-balance simulation definition."""

    __tablename__ = "scenarios"
    __table_args__ = (
        CheckConstraint("loss_fraction >= 0.0 AND loss_fraction <= 1.0", name="scenario_loss_range"),
        CheckConstraint("extra_supply_mm3 >= 0.0", name="scenario_extra_supply_nonneg"),
        CheckConstraint("supply_cut_mm3 >= 0.0", name="scenario_supply_cut_nonneg"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    scope_type: Mapped[str] = mapped_column(String(24), nullable=False)  # wilaya | group | national
    primary_wilaya_code: Mapped[str | None] = mapped_column(
        ForeignKey("wilayas.code", ondelete="SET NULL"),
        nullable=True,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    inflow_case: Mapped[str] = mapped_column(String(24), default="central", nullable=False)
    loss_fraction: Mapped[float] = mapped_column(Float, default=0.15, nullable=False)
    extra_supply_mm3: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    supply_cut_mm3: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    dataset_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("dataset_files.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("sources.id", ondelete="SET NULL"),
        nullable=True,
    )
    run_status: Mapped[str] = mapped_column(String(24), default="CREATED", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    inputs: Mapped[list["ScenarioInput"]] = relationship(
        back_populates="scenario",
        cascade="all, delete-orphan",
    )
    results: Mapped[list["ScenarioResult"]] = relationship(
        back_populates="scenario",
        cascade="all, delete-orphan",
    )


class ModelInference(Base):
    """Persisted output from an AI adapter inference call."""

    __tablename__ = "model_inferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    model_version: Mapped[str] = mapped_column(String(40), nullable=False)
    wilaya_code: Mapped[str | None] = mapped_column(
        ForeignKey("wilayas.code", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    target_variable: Mapped[str] = mapped_column(String(64), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    predicted_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    lower_bound: Mapped[float | None] = mapped_column(Float, nullable=True)
    upper_bound: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(16), default=CANONICAL_VOLUME_UNIT, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=DataStatus.FORECAST.value, nullable=False)
    quality: Mapped[str] = mapped_column(String(32), default=DataQuality.UNKNOWN.value, nullable=False)
    adapter_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ScenarioInput(Base):
    """Normalized parameter or scope wilaya entry attached to a Scenario."""

    __tablename__ = "scenario_inputs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[int] = mapped_column(
        ForeignKey("scenarios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    wilaya_code: Mapped[str | None] = mapped_column(
        ForeignKey("wilayas.code", ondelete="RESTRICT"),
        nullable=True,
    )
    parameter_type: Mapped[str] = mapped_column(String(64), nullable=False)
    sector: Mapped[str | None] = mapped_column(String(32), nullable=True)
    numeric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    text_value: Mapped[str | None] = mapped_column(String(160), nullable=True)
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("sources.id", ondelete="SET NULL"),
        nullable=True,
    )
    model_inference_id: Mapped[int | None] = mapped_column(
        ForeignKey("model_inferences.id", ondelete="SET NULL"),
        nullable=True,
    )

    scenario: Mapped["Scenario"] = relationship(back_populates="inputs")


class ScenarioResult(Base):
    """Monthly simulated output for a Scenario (per wilaya or aggregate)."""

    __tablename__ = "scenario_results"
    __table_args__ = (
        Index("ix_scenario_result_lookup", "scenario_id", "wilaya_code", "period_start"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[int] = mapped_column(
        ForeignKey("scenarios.id", ondelete="CASCADE"),
        nullable=False,
    )
    wilaya_code: Mapped[str | None] = mapped_column(
        ForeignKey("wilayas.code", ondelete="RESTRICT"),
        nullable=True,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    baseline_supply_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_demand_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_storage_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    scenario_supply_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    scenario_demand_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    scenario_storage_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    storage_low_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    storage_central_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    storage_high_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    shortage_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    coverage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    industry_demand_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    services_demand_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    agriculture_demand_mm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    depletion_window_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default=DataStatus.SIMULATED.value, nullable=False)
    quality: Mapped[str] = mapped_column(String(32), default=DataQuality.MEDIUM.value, nullable=False)
    provenance_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    scenario: Mapped["Scenario"] = relationship(back_populates="results")


class AllocationRun(Base):
    """Metadata for a water-allocation comparison run."""

    __tablename__ = "allocation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wilaya_code: Mapped[str | None] = mapped_column(
        ForeignKey("wilayas.code", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    scenario_id: Mapped[int | None] = mapped_column(
        ForeignKey("scenarios.id", ondelete="SET NULL"),
        nullable=True,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    available_supply_mm3: Mapped[float] = mapped_column(Float, nullable=False)
    methods_compared: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=DataStatus.SIMULATED.value, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    results: Mapped[list["AllocationResult"]] = relationship(
        back_populates="allocation_run",
        cascade="all, delete-orphan",
    )


class AllocationResult(Base):
    """Sector-level output for one method in an AllocationRun."""

    __tablename__ = "allocation_results"
    __table_args__ = (
        CheckConstraint("sector IN ('industry', 'services', 'agriculture')", name="alloc_valid_sector"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    allocation_run_id: Mapped[int] = mapped_column(
        ForeignKey("allocation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    sector: Mapped[str] = mapped_column(String(32), nullable=False)
    demand_mm3: Mapped[float] = mapped_column(Float, nullable=False)
    delivered_mm3: Mapped[float] = mapped_column(Float, nullable=False)
    unmet_mm3: Mapped[float] = mapped_column(Float, nullable=False)
    coverage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    worst_served_coverage_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    binding_constraints: Mapped[str | None] = mapped_column(Text, nullable=True)
    supply_total_mm3: Mapped[float] = mapped_column(Float, nullable=False)
    simulation_status: Mapped[str] = mapped_column(String(32), nullable=False)

    allocation_run: Mapped["AllocationRun"] = relationship(back_populates="results")


class Decision(Base):
    """Explicit human decision record linked to a wilaya and optional scenario/allocation."""

    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wilaya_code: Mapped[str] = mapped_column(
        ForeignKey("wilayas.code", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    scenario_id: Mapped[int | None] = mapped_column(
        ForeignKey("scenarios.id", ondelete="SET NULL"),
        nullable=True,
    )
    allocation_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("allocation_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    chosen_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    decided_by: Mapped[str] = mapped_column(String(120), nullable=False)
    decision_status: Mapped[str] = mapped_column(String(32), default="APPROVED", nullable=False)
    effective_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    wilaya: Mapped["Wilaya"] = relationship(back_populates="decisions")
