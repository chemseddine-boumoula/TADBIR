"""AI adapter orchestration and ModelInference persistence service."""

from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.ai.adapter import AdapterPredictionRequest, ModelAdapter
from app.ai.baseline import BaselineAdapter
from app.ai.mizan_adapter import MizanAdapter
from app.core.config import get_settings
from app.core.errors import NotFoundError, ValidationError
from app.core.periods import parse_year_month
from app.persistence.models import ModelInference
from app.persistence.repositories import (
    DatasetRepository,
    ModelInferenceRepository,
    ResourceRepository,
    WilayaRepository,
)
from app.resources.domain import compute_served_volume
from app.resources.service import latest_links_per_asset
from app.schemas.ai import ModelCard, ModelPrediction, ModelPredictRequest


class AIService:
    """Service layer exposing optional AI adapter metadata and persisted inferences."""

    def __init__(
        self,
        db: Session,
        *,
        adapter: ModelAdapter | None = None,
    ) -> None:
        self.db = db
        self.wilaya_repo = WilayaRepository(db)
        self.resource_repo = ResourceRepository(db)
        self.dataset_repo = DatasetRepository(db)
        self.inference_repo = ModelInferenceRepository(db)
        if adapter is not None:
            self.adapter = adapter
        else:
            settings = get_settings()
            if settings.ai_adapter == "mizan":
                self.adapter = MizanAdapter(csv_path=settings.mizan_forecast_csv)
            else:
                self.adapter = BaselineAdapter(available=settings.ai_enabled)

    def describe_model(self) -> ModelCard:
        """Return ModelCard metadata for the configured adapter."""
        return self.adapter.describe()

    def _load_historical_series(
        self,
        *,
        wilaya_code: str,
        target_variable: str,
        before_date: date,
        dataset_file_id: int | None,
    ) -> tuple[tuple[date, float], ...]:
        """Read-only extraction of stored monthly series strictly prior to target period."""
        monthly_totals: dict[date, float] = defaultdict(float)

        if target_variable == "demand":
            demands = self.resource_repo.list_demands(
                wilaya_code=wilaya_code,
                dataset_file_id=dataset_file_id,
            )
            for row in demands:
                if row.period_start < before_date:
                    monthly_totals[row.period_start] = round(
                        monthly_totals[row.period_start] + row.value, 6
                    )
        elif target_variable == "storage":
            hosted_ids = {
                a.id
                for a in self.resource_repo.list_assets(wilaya_code=wilaya_code, role="hosted")
            }
            if hosted_ids:
                obs_rows = self.resource_repo.list_observations(
                    variable="storage",
                    dataset_file_id=dataset_file_id,
                )
                for obs in obs_rows:
                    if obs.asset_id in hosted_ids and obs.period_start < before_date:
                        monthly_totals[obs.period_start] = round(
                            monthly_totals[obs.period_start] + obs.value, 6
                        )
        else:
            active_links = latest_links_per_asset(
                self.resource_repo.list_service_links(wilaya_code=wilaya_code)
            )
            share_by_asset = {lnk.asset_id: lnk.service_share for lnk in active_links}
            if share_by_asset:
                obs_rows = self.resource_repo.list_observations(
                    variable=target_variable,
                    dataset_file_id=dataset_file_id,
                )
                for obs in obs_rows:
                    share = share_by_asset.get(obs.asset_id)
                    if share is not None and obs.period_start < before_date:
                        served = compute_served_volume(obs.value, share)
                        if served is not None:
                            monthly_totals[obs.period_start] = round(
                                monthly_totals[obs.period_start] + served, 6
                            )

        return tuple(sorted(monthly_totals.items(), key=lambda pair: pair[0]))

    def predict_and_persist(self, payload: ModelPredictRequest) -> ModelPrediction:
        """Validate request, invoke active AI adapter (or fallback), and persist ModelInference."""
        if self.wilaya_repo.get_by_code(payload.wilaya_code) is None:
            raise NotFoundError(
                message=f"Wilaya {payload.wilaya_code} not found",
                details=[{"field": "wilaya_code", "issue": "wilaya not loaded in database"}],
            )

        try:
            period_start, period_end = parse_year_month(payload.period)
        except ValueError as exc:
            raise ValidationError(
                message="Invalid forecast period",
                details=[{"field": "period", "issue": str(exc)}],
            ) from exc

        if payload.dataset_file_id is not None:
            if self.dataset_repo.get(payload.dataset_file_id) is None:
                raise NotFoundError(
                    message=f"DatasetFile {payload.dataset_file_id} not found",
                    details=[{"field": "dataset_file_id", "issue": "dataset not found"}],
                )

        if self.adapter.is_available():
            series = self._load_historical_series(
                wilaya_code=payload.wilaya_code,
                target_variable=payload.target_variable,
                before_date=period_start,
                dataset_file_id=payload.dataset_file_id,
            )
        else:
            series = ()

        prediction = self.adapter.predict(
            AdapterPredictionRequest(
                wilaya_code=payload.wilaya_code,
                target_variable=payload.target_variable,
                period=payload.period,
                period_start=period_start,
                period_end=period_end,
                historical_series=series,
            )
        )

        record = ModelInference(
            model_name=prediction.model_name,
            model_version=prediction.model_version,
            wilaya_code=prediction.wilaya_code,
            target_variable=prediction.target_variable,
            period_start=prediction.period_start,
            period_end=prediction.period_end,
            predicted_value=prediction.predicted_value,
            lower_bound=prediction.lower_bound,
            upper_bound=prediction.upper_bound,
            unit=prediction.unit,
            status=prediction.status.value,
            quality=prediction.quality.value,
            adapter_available=prediction.adapter_available,
        )
        self.inference_repo.add(record)
        self.db.commit()
        self.db.refresh(record)

        return prediction.model_copy(
            update={
                "inference_id": record.id,
                "created_at": record.created_at,
            }
        )
