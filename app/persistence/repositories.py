"""SQLAlchemy repositories for TADBIR persistence."""

from datetime import date
from typing import Generic, TypeVar

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.persistence.models import (
    AllocationResult,
    AllocationRun,
    AssetServiceLink,
    DatasetColumnMapping,
    DatasetFile,
    DatasetStagingRow,
    Decision,
    ModelInference,
    Observation,
    Scenario,
    ScenarioInput,
    ScenarioResult,
    SectorDemand,
    Source,
    Transfer,
    WaterAsset,
    Wilaya,
)
from app.persistence.session import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """Generic repository helper providing common CRUD operations."""

    def __init__(self, db: Session, model: type[ModelT]) -> None:
        self.db = db
        self.model = model

    def get(self, entity_id: object) -> ModelT | None:
        """Fetch an entity by primary key."""
        return self.db.get(self.model, entity_id)

    def list_all(self) -> list[ModelT]:
        """Return all rows for the model."""
        return list(self.db.scalars(select(self.model)).all())

    def add(self, instance: ModelT) -> ModelT:
        """Stage an entity in the current session."""
        self.db.add(instance)
        return instance


class WilayaRepository(BaseRepository[Wilaya]):
    """Repository for Algeria's 69 wilayas."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Wilaya)

    def list_ordered(self) -> list[Wilaya]:
        """Return all wilayas ordered by code ('01'..'69')."""
        stmt = select(Wilaya).order_by(Wilaya.code.asc())
        return list(self.db.scalars(stmt).all())

    def get_by_code(self, code: str) -> Wilaya | None:
        """Fetch a single wilaya by its 2-character code."""
        return self.db.get(Wilaya, code)

    def count(self) -> int:
        """Return total number of wilayas persisted."""
        return int(self.db.scalar(select(func.count()).select_from(Wilaya)) or 0)


class SourceRepository(BaseRepository[Source]):
    """Repository for data provenance sources."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Source)

    def get_by_code(self, code: str) -> Source | None:
        """Fetch a source by unique code."""
        stmt = select(Source).where(Source.code == code)
        return self.db.scalar(stmt)

    def get_or_create(
        self,
        *,
        code: str,
        name: str,
        source_type: str,
        organization: str | None = None,
        description: str | None = None,
    ) -> Source:
        """Return existing source or create a new one."""
        existing = self.get_by_code(code)
        if existing is not None:
            return existing
        source = Source(
            code=code,
            name=name,
            source_type=source_type,
            organization=organization,
            description=description,
        )
        self.db.add(source)
        self.db.flush()
        return source


class ResourceRepository:
    """Repository for water assets, reservoirs, service links, transfers, and observations."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_assets(
        self,
        *,
        wilaya_code: str | None = None,
        role: str | None = None,
    ) -> list[WaterAsset]:
        """List water assets optionally filtered by wilaya and role ('hosted' or 'serves')."""
        stmt = (
            select(WaterAsset)
            .options(
                joinedload(WaterAsset.reservoir),
                joinedload(WaterAsset.source),
                selectinload(WaterAsset.service_links),
            )
            .order_by(WaterAsset.code.asc())
        )

        if wilaya_code is not None:
            if role == "hosted":
                stmt = stmt.where(WaterAsset.host_wilaya_code == wilaya_code)
            elif role == "serves":
                served_subq = select(AssetServiceLink.asset_id).where(
                    AssetServiceLink.wilaya_code == wilaya_code
                )
                stmt = stmt.where(WaterAsset.id.in_(served_subq))
            else:
                served_subq = select(AssetServiceLink.asset_id).where(
                    AssetServiceLink.wilaya_code == wilaya_code
                )
                stmt = stmt.where(
                    or_(
                        WaterAsset.host_wilaya_code == wilaya_code,
                        WaterAsset.id.in_(served_subq),
                    )
                )

        return list(self.db.scalars(stmt).unique().all())

    def get_asset(self, asset_id: int) -> WaterAsset | None:
        """Fetch a single water asset with reservoir and service links."""
        stmt = (
            select(WaterAsset)
            .options(
                joinedload(WaterAsset.reservoir),
                joinedload(WaterAsset.source),
                selectinload(WaterAsset.service_links),
            )
            .where(WaterAsset.id == asset_id)
        )
        return self.db.scalar(stmt)

    def list_observations(
        self,
        *,
        asset_id: int | None = None,
        variable: str | None = None,
        period_from: date | None = None,
        period_to: date | None = None,
        dataset_file_id: int | None = None,
    ) -> list[Observation]:
        """List asset observations filtered by asset, variable, and period bounds."""
        stmt = (
            select(Observation)
            .options(joinedload(Observation.asset), joinedload(Observation.source))
            .order_by(Observation.asset_id.asc(), Observation.period_start.asc())
        )
        if asset_id is not None:
            stmt = stmt.where(Observation.asset_id == asset_id)
        if variable is not None:
            stmt = stmt.where(Observation.variable == variable)
        if period_from is not None:
            stmt = stmt.where(Observation.period_start >= period_from)
        if period_to is not None:
            stmt = stmt.where(Observation.period_end <= period_to)
        if dataset_file_id is not None:
            stmt = stmt.where(Observation.dataset_file_id == dataset_file_id)
        return list(self.db.scalars(stmt).all())

    def latest_observations_map(self, variable: str) -> dict[int, Observation]:
        """Return the latest Observation per asset_id for a given variable."""
        stmt = (
            select(Observation)
            .where(Observation.variable == variable)
            .order_by(Observation.asset_id.asc(), Observation.period_start.desc())
        )
        latest: dict[int, Observation] = {}
        for obs in self.db.scalars(stmt).all():
            if obs.asset_id not in latest:
                latest[obs.asset_id] = obs
        return latest

    def list_service_links(
        self,
        *,
        wilaya_code: str | None = None,
        asset_id: int | None = None,
    ) -> list[AssetServiceLink]:
        """List asset service links optionally filtered by wilaya or asset."""
        stmt = select(AssetServiceLink).order_by(
            AssetServiceLink.asset_id.asc(),
            AssetServiceLink.period_start.desc(),
            AssetServiceLink.wilaya_code.asc(),
        )
        if wilaya_code is not None:
            stmt = stmt.where(AssetServiceLink.wilaya_code == wilaya_code)
        if asset_id is not None:
            stmt = stmt.where(AssetServiceLink.asset_id == asset_id)
        return list(self.db.scalars(stmt).all())

    def list_transfers(
        self,
        *,
        wilaya_code: str | None = None,
        period_start: date | None = None,
        period_end: date | None = None,
    ) -> list[Transfer]:
        """List inter-wilaya transfers."""
        stmt = select(Transfer).order_by(Transfer.period_start.desc(), Transfer.code.asc())
        if wilaya_code is not None:
            stmt = stmt.where(
                or_(
                    Transfer.from_wilaya_code == wilaya_code,
                    Transfer.to_wilaya_code == wilaya_code,
                )
            )
        if period_start is not None:
            stmt = stmt.where(Transfer.period_start >= period_start)
        if period_end is not None:
            stmt = stmt.where(Transfer.period_end <= period_end)
        return list(self.db.scalars(stmt).all())

    def list_demands(
        self,
        *,
        wilaya_code: str | None = None,
        period_from: date | None = None,
        period_to: date | None = None,
        dataset_file_id: int | None = None,
    ) -> list[SectorDemand]:
        """List sector demands."""
        stmt = select(SectorDemand).order_by(
            SectorDemand.wilaya_code.asc(),
            SectorDemand.period_start.asc(),
            SectorDemand.sector.asc(),
        )
        if wilaya_code is not None:
            stmt = stmt.where(SectorDemand.wilaya_code == wilaya_code)
        if period_from is not None:
            stmt = stmt.where(SectorDemand.period_start >= period_from)
        if period_to is not None:
            stmt = stmt.where(SectorDemand.period_end <= period_to)
        if dataset_file_id is not None:
            stmt = stmt.where(SectorDemand.dataset_file_id == dataset_file_id)
        return list(self.db.scalars(stmt).all())


class ScenarioRepository(BaseRepository[Scenario]):
    """Repository for scenarios, inputs, and simulated monthly results."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Scenario)

    def get_with_details(self, scenario_id: int) -> Scenario | None:
        """Fetch scenario with inputs and ordered monthly results."""
        stmt = (
            select(Scenario)
            .options(
                selectinload(Scenario.inputs),
                selectinload(Scenario.results),
            )
            .where(Scenario.id == scenario_id)
        )
        return self.db.scalar(stmt)

    def get_dataset_file(self, dataset_file_id: int) -> DatasetFile | None:
        """Fetch an optional DatasetFile reference."""
        return self.db.get(DatasetFile, dataset_file_id)

    def get_model_inference(self, inference_id: int) -> ModelInference | None:
        """Fetch an optional AI inference record."""
        return self.db.get(ModelInference, inference_id)

    def replace_results(self, scenario: Scenario, results: list[ScenarioResult]) -> None:
        """Replace stored scenario results atomically for a fresh run."""
        scenario.results.clear()
        self.db.flush()
        for row in results:
            scenario.results.append(row)
        self.db.flush()

    def add_input(self, scenario_input: ScenarioInput) -> ScenarioInput:
        """Attach a ScenarioInput row."""
        self.db.add(scenario_input)
        return scenario_input


class AllocationRepository(BaseRepository[AllocationRun]):
    """Repository for persisted allocation comparison runs and sector results."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, AllocationRun)

    def get_with_results(self, run_id: int) -> AllocationRun | None:
        """Fetch an AllocationRun with its AllocationResult rows."""
        stmt = (
            select(AllocationRun)
            .options(selectinload(AllocationRun.results))
            .where(AllocationRun.id == run_id)
        )
        return self.db.scalar(stmt)

    def add_results(self, run: AllocationRun, results: list[AllocationResult]) -> None:
        """Attach AllocationResult rows to a flushed AllocationRun."""
        for row in results:
            run.results.append(row)
        self.db.flush()


class DecisionRepository(BaseRepository[Decision]):
    """Repository for persisted human water-allocation decisions."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Decision)

    def list_filtered(
        self,
        *,
        wilaya_code: str | None = None,
        scenario_id: int | None = None,
        allocation_run_id: int | None = None,
        decision_status: str | None = None,
    ) -> list[Decision]:
        """List decisions ordered newest first with optional filters."""
        stmt = select(Decision).order_by(Decision.created_at.desc(), Decision.id.desc())
        if wilaya_code is not None:
            stmt = stmt.where(Decision.wilaya_code == wilaya_code)
        if scenario_id is not None:
            stmt = stmt.where(Decision.scenario_id == scenario_id)
        if allocation_run_id is not None:
            stmt = stmt.where(Decision.allocation_run_id == allocation_run_id)
        if decision_status is not None:
            stmt = stmt.where(Decision.decision_status == decision_status)
        return list(self.db.scalars(stmt).all())


class DatasetRepository(BaseRepository[DatasetFile]):
    """Repository for CSV upload metadata, column mappings, and staged rows."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, DatasetFile)

    def get_with_details(self, dataset_id: int) -> DatasetFile | None:
        """Fetch a DatasetFile with source, mappings, and ordered staging rows."""
        stmt = (
            select(DatasetFile)
            .options(
                joinedload(DatasetFile.source),
                selectinload(DatasetFile.column_mappings),
                selectinload(DatasetFile.staging_rows),
            )
            .where(DatasetFile.id == dataset_id)
        )
        return self.db.scalar(stmt)

    def list_datasets(
        self,
        *,
        category: str | None = None,
        upload_status: str | None = None,
    ) -> list[DatasetFile]:
        """List uploaded datasets newest first with optional category/status filters."""
        stmt = (
            select(DatasetFile)
            .options(joinedload(DatasetFile.source))
            .order_by(DatasetFile.created_at.desc(), DatasetFile.id.desc())
        )
        if category is not None:
            stmt = stmt.where(DatasetFile.category == category)
        if upload_status is not None:
            stmt = stmt.where(DatasetFile.upload_status == upload_status)
        return list(self.db.scalars(stmt).all())

    def replace_mappings(self, dataset: DatasetFile, mappings: list[DatasetColumnMapping]) -> None:
        """Replace column mappings atomically before staging."""
        dataset.column_mappings.clear()
        self.db.flush()
        for entry in mappings:
            dataset.column_mappings.append(entry)
        self.db.flush()

    def replace_staging_rows(self, dataset: DatasetFile, rows: list[DatasetStagingRow]) -> None:
        """Replace staged rows atomically on validation/staging."""
        dataset.staging_rows.clear()
        self.db.flush()
        for row in rows:
            dataset.staging_rows.append(row)
        self.db.flush()

    def get_wilaya_codes_set(self) -> set[str]:
        """Return set of all valid wilaya codes currently persisted."""
        return set(self.db.scalars(select(Wilaya.code)).all())

    def get_assets_by_code(self) -> dict[str, WaterAsset]:
        """Return mapping of WaterAsset.code -> WaterAsset."""
        assets = self.db.scalars(select(WaterAsset)).all()
        return {a.code: a for a in assets}

    def existing_sector_demand_keys(self) -> set[tuple[str, date, date, str]]:
        """Return existing (wilaya_code, period_start, period_end, sector) keys."""
        rows = self.db.execute(
            select(
                SectorDemand.wilaya_code,
                SectorDemand.period_start,
                SectorDemand.period_end,
                SectorDemand.sector,
            )
        ).all()
        return {(r[0], r[1], r[2], r[3]) for r in rows}

    def existing_observation_keys(self) -> set[tuple[int, str, date, date]]:
        """Return existing (asset_id, variable, period_start, period_end) keys."""
        rows = self.db.execute(
            select(
                Observation.asset_id,
                Observation.variable,
                Observation.period_start,
                Observation.period_end,
            )
        ).all()
        return {(r[0], r[1], r[2], r[3]) for r in rows}


class ModelInferenceRepository(BaseRepository[ModelInference]):
    """Repository for persisted AI adapter inference records."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, ModelInference)

    def list_for_wilaya(self, wilaya_code: str) -> list[ModelInference]:
        """Return persisted inferences for a wilaya ordered newest first."""
        stmt = (
            select(ModelInference)
            .where(ModelInference.wilaya_code == wilaya_code)
            .order_by(ModelInference.created_at.desc(), ModelInference.id.desc())
        )
        return list(self.db.scalars(stmt).all())
