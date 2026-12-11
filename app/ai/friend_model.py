"""Skeleton adapter for the external AI model (rainfall / inflow / storage forecasting).

Select it with:  TADBIR_AI_ADAPTER=friend_model  TADBIR_AI_ENABLED=true

Fill in `_run_model` only. Everything else (availability, model card, never fabricating
values, the insufficient-data fallback, bounds check) is handled here so the model
stays advisory and cannot alter the water balance.
"""

from app.ai.adapter import AdapterPredictionRequest, ModelAdapter
from app.core.constants import CANONICAL_VOLUME_UNIT, DataQuality, DataStatus
from app.schemas.ai import SUPPORTED_AI_TARGETS, ModelCard, ModelPrediction

MODEL_NAME = "friend_model"  # TODO: real model name
MODEL_VERSION = "0.0.1"  # TODO: bump on every retrain
MIN_SAMPLES = 12  # TODO: minimum monthly history the model needs


class FriendModelAdapter(ModelAdapter):
    """Wraps the external model behind the standard ModelAdapter contract."""

    def __init__(self, *, available: bool = True) -> None:
        self._available = available

    def is_available(self) -> bool:
        return self._available

    def describe(self) -> ModelCard:
        avail = self.is_available()
        return ModelCard(
            model_name=MODEL_NAME,
            model_version=MODEL_VERSION,
            adapter_type="external_ml",
            available=avail,
            status="ready" if avail else "unavailable",
            description="TODO: what the model predicts, training data, evaluation metric vs baseline.",
            supported_targets=list(SUPPORTED_AI_TARGETS),
            unit=CANONICAL_VOLUME_UNIT,
            min_samples_required=MIN_SAMPLES,
            scope_note="Advisory only; never alters water balance, allocation or decisions.",
        )

    def _run_model(
        self, request: AdapterPredictionRequest
    ) -> tuple[float, float, float]:
        """Return (predicted, lower, upper) in Mm3 for request.period.

        TODO: call the real model here (local code, ONNX file, or HTTP service).
        `request.historical_series` is a tuple of (month_start, value_mm3) strictly before
        the target period.
        """
        raise NotImplementedError("Plug the real model in here")

    def _base(self, request: AdapterPredictionRequest, **overrides: object) -> ModelPrediction:
        data: dict[str, object] = {
            "model_name": MODEL_NAME,
            "model_version": MODEL_VERSION,
            "adapter_available": self.is_available(),
            "sufficient_data": False,
            "prediction_status": "insufficient_data",
            "wilaya_code": request.wilaya_code,
            "target_variable": request.target_variable,
            "period": request.period,
            "period_start": request.period_start,
            "period_end": request.period_end,
            "unit": CANONICAL_VOLUME_UNIT,
            "status": DataStatus.FORECAST,
            "quality": DataQuality.UNKNOWN,
            "sample_count": len(request.historical_series),
        }
        data.update(overrides)
        return ModelPrediction(**data)  # type: ignore[arg-type]

    def predict(self, request: AdapterPredictionRequest) -> ModelPrediction:
        if not self.is_available():
            return self._base(
                request,
                prediction_status="adapter_unavailable",
                message="AI adapter unavailable; no prediction produced.",
            )
        if len(request.historical_series) < MIN_SAMPLES:
            return self._base(
                request,
                message=f"Insufficient data: need at least {MIN_SAMPLES} monthly samples.",
            )

        predicted, lower, upper = self._run_model(request)
        if not (0.0 <= lower <= predicted <= upper):
            # Never persist a nonsensical forecast; surface it as unavailable instead.
            return self._base(
                request,
                prediction_status="adapter_unavailable",
                message="Model returned values outside a valid range; discarded.",
            )
        return self._base(
            request,
            sufficient_data=True,
            prediction_status="ok",
            predicted_value=round(predicted, 6),
            lower_bound=round(lower, 6),
            upper_bound=round(upper, 6),
            quality=DataQuality.MEDIUM,
        )
