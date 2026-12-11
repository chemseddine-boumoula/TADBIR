"""Historical monthly percentile baseline AI adapter (pure, deterministic)."""

import math
from collections.abc import Sequence

from app.ai.adapter import AdapterPredictionRequest, ModelAdapter
from app.core.constants import CANONICAL_VOLUME_UNIT, DataQuality, DataStatus
from app.schemas.ai import SUPPORTED_AI_TARGETS, ModelCard, ModelPrediction

DEFAULT_MIN_HISTORICAL_SAMPLES = 3


def compute_linear_percentile(sorted_values: Sequence[float], quantile: float) -> float:
    """Compute linear-interpolated empirical quantile in [0.0, 1.0] from sorted values."""
    if not sorted_values:
        raise ValueError("Cannot compute percentile of empty sequence")
    if quantile < 0.0 or quantile > 1.0:
        raise ValueError("quantile must be in [0.0, 1.0]")
    if len(sorted_values) == 1:
        return round(float(sorted_values[0]), 6)

    pos = quantile * (len(sorted_values) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return round(float(sorted_values[lo]), 6)
    val = sorted_values[lo] + (pos - lo) * (sorted_values[hi] - sorted_values[lo])
    return round(float(val), 6)


class BaselineAdapter(ModelAdapter):
    """Non-invasive historical monthly percentile baseline adapter.

    Uses P25 / P50 / P75 empirical percentiles from stored historical data when
    sufficient records exist; otherwise returns an explicit insufficient-data
    or adapter-unavailable response without fabricating numbers.
    """

    MODEL_NAME = "historical_monthly_percentiles_baseline"
    MODEL_VERSION = "0.1.0"
    ADAPTER_TYPE = "baseline_statistical"

    def __init__(
        self,
        *,
        available: bool = True,
        min_samples: int = DEFAULT_MIN_HISTORICAL_SAMPLES,
    ) -> None:
        self._available = available
        self._min_samples = max(1, min_samples)

    def is_available(self) -> bool:
        """Return whether this baseline adapter is currently enabled."""
        return self._available

    def describe(self) -> ModelCard:
        """Describe baseline adapter capabilities and governance boundaries."""
        avail = self.is_available()
        return ModelCard(
            model_name=self.MODEL_NAME,
            model_version=self.MODEL_VERSION,
            adapter_type=self.ADAPTER_TYPE,
            available=avail,
            status="ready" if avail else "unavailable",
            description=(
                "Historical monthly percentile baseline (P25/P50/P75) over stored "
                "domain observations. Never fabricates values when history is insufficient."
            ),
            supported_targets=list(SUPPORTED_AI_TARGETS),
            unit=CANONICAL_VOLUME_UNIT,
            min_samples_required=self._min_samples,
            scope_note=(
                "Advisory only: predictions may enter scenarios as optional exogenous "
                "inputs and never alter water-balance accounting, CSV validation, "
                "allocation rules, or human decisions."
            ),
        )

    def predict(self, request: AdapterPredictionRequest) -> ModelPrediction:
        """Compute P25/P50/P75 percentiles if sufficient history exists, else return explicit fallback."""
        if not self.is_available():
            return ModelPrediction(
                model_name=self.MODEL_NAME,
                model_version=self.MODEL_VERSION,
                adapter_available=False,
                sufficient_data=False,
                prediction_status="adapter_unavailable",
                wilaya_code=request.wilaya_code,
                target_variable=request.target_variable,
                period=request.period,
                period_start=request.period_start,
                period_end=request.period_end,
                predicted_value=None,
                lower_bound=None,
                upper_bound=None,
                unit=CANONICAL_VOLUME_UNIT,
                status=DataStatus.FORECAST,
                quality=DataQuality.UNKNOWN,
                sample_count=0,
                percentile_basis=None,
                message="AI adapter is unavailable; system remains operational without AI",
            )

        prior = [
            (dt, val)
            for dt, val in request.historical_series
            if dt < request.period_start and math.isfinite(val)
        ]
        same_month_vals = sorted(
            val for dt, val in prior if dt.month == request.period_start.month
        )
        all_vals = sorted(val for _dt, val in prior)

        if len(same_month_vals) >= self._min_samples:
            chosen_vals = same_month_vals
            basis = "same_calendar_month"
            quality = DataQuality.MEDIUM
            note = (
                f"Empirical percentiles from {len(chosen_vals)} historical observations "
                f"for month {request.period_start.month:02d}"
            )
        elif len(all_vals) >= self._min_samples:
            chosen_vals = all_vals
            basis = "all_historical_months"
            quality = DataQuality.LOW
            note = (
                f"Empirical percentiles from {len(chosen_vals)} historical monthly observations "
                f"(fewer than {self._min_samples} samples for month {request.period_start.month:02d})"
            )
        else:
            return ModelPrediction(
                model_name=self.MODEL_NAME,
                model_version=self.MODEL_VERSION,
                adapter_available=True,
                sufficient_data=False,
                prediction_status="insufficient_data",
                wilaya_code=request.wilaya_code,
                target_variable=request.target_variable,
                period=request.period,
                period_start=request.period_start,
                period_end=request.period_end,
                predicted_value=None,
                lower_bound=None,
                upper_bound=None,
                unit=CANONICAL_VOLUME_UNIT,
                status=DataStatus.FORECAST,
                quality=DataQuality.UNKNOWN,
                sample_count=len(all_vals),
                percentile_basis=None,
                message=(
                    f"insufficient data: found {len(all_vals)} historical observation(s) prior to "
                    f"{request.period}; minimum {self._min_samples} required"
                ),
            )

        p25 = compute_linear_percentile(chosen_vals, 0.25)
        p50 = compute_linear_percentile(chosen_vals, 0.50)
        p75 = compute_linear_percentile(chosen_vals, 0.75)

        return ModelPrediction(
            model_name=self.MODEL_NAME,
            model_version=self.MODEL_VERSION,
            adapter_available=True,
            sufficient_data=True,
            prediction_status="ok",
            wilaya_code=request.wilaya_code,
            target_variable=request.target_variable,
            period=request.period,
            period_start=request.period_start,
            period_end=request.period_end,
            predicted_value=p50,
            lower_bound=p25,
            upper_bound=p75,
            unit=CANONICAL_VOLUME_UNIT,
            status=DataStatus.FORECAST,
            quality=quality,
            sample_count=len(chosen_vals),
            percentile_basis=basis,
            message=note,
        )
