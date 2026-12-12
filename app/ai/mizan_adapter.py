"""MIZAN LSTM forecast adapter.

Serves the precomputed forecast CSV produced offline by the MIZAN model
(no torch dependency at runtime, works offline). Advisory only: it never
touches the water balance, allocation or decisions.
"""

import csv
from functools import lru_cache
from pathlib import Path

from app.ai.adapter import AdapterPredictionRequest, ModelAdapter
from app.core.constants import DataQuality, DataStatus
from app.schemas.ai import ModelCard, ModelPrediction

MIZAN_TARGETS: tuple[str, ...] = ("wai", "crisis_probability")
_COLUMNS = {
    "wai": ("Predicted_WAI", "index"),
    "crisis_probability": ("Crisis_Probability", "probability"),
}
MAX_MIZAN_WILAYA = 58

NOTE = (
    "Advisory only. Trained on synthetic data; on the 2016-2026 test period it did "
    "not beat a simple monthly-climatology baseline (MAE 0.0824 vs 0.0827)."
)


@lru_cache(maxsize=4)
def _load(path: str) -> dict[tuple[int, str], dict[str, str]]:
    p = Path(path)
    if not p.is_file():
        return {}
    rows: dict[tuple[int, str], dict[str, str]] = {}
    with p.open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            rows[(int(r["Wilaya_Code"]), r["Forecast_YM"])] = r
    return rows


class MizanAdapter(ModelAdapter):
    """Read-only adapter over the MIZAN forecast timeline CSV."""

    MODEL_NAME = "mizan_lstm_water_crisis"
    MODEL_VERSION = "2026-12-11"
    ADAPTER_TYPE = "precomputed_forecast_csv"

    def __init__(self, *, csv_path: str, available: bool = True) -> None:
        self._path = csv_path
        self._available = available

    def _rows(self) -> dict[tuple[int, str], dict[str, str]]:
        return _load(self._path)

    def is_available(self) -> bool:
        return self._available and bool(self._rows())

    def describe(self) -> ModelCard:
        avail = self.is_available()
        yms = sorted({ym for _, ym in self._rows()})
        horizon = f"{yms[0]} to {yms[-1]}" if yms else "n/a"
        return ModelCard(
            model_name=self.MODEL_NAME,
            model_version=self.MODEL_VERSION,
            adapter_type=self.ADAPTER_TYPE,
            available=avail,
            status="ready" if avail else "unavailable",
            description=(
                "LSTM forecast of the Water Availability Index (WAI) and crisis "
                f"probability for 58 wilayas, monthly, horizon {horizon}."
            ),
            supported_targets=list(MIZAN_TARGETS),
            unit="index / probability",
            min_samples_required=0,
            scope_note=NOTE,
        )

    def _result(self, req: AdapterPredictionRequest, **kw) -> ModelPrediction:
        base = dict(
            model_name=self.MODEL_NAME,
            model_version=self.MODEL_VERSION,
            adapter_available=self.is_available(),
            wilaya_code=req.wilaya_code,
            target_variable=req.target_variable,
            period=req.period,
            period_start=req.period_start,
            period_end=req.period_end,
            status=DataStatus.FORECAST,
            quality=DataQuality.LOW,
        )
        base.update(kw)
        return ModelPrediction(**base)

    def predict(self, request: AdapterPredictionRequest) -> ModelPrediction:
        if not self.is_available():
            return self._result(
                request,
                sufficient_data=False,
                prediction_status="adapter_unavailable",
                message="MIZAN forecast file not found or adapter disabled.",
            )
        col = _COLUMNS.get(request.target_variable)
        if col is None:
            return self._result(
                request,
                sufficient_data=False,
                prediction_status="insufficient_data",
                message=f"Target not supported by MIZAN; supported: {', '.join(MIZAN_TARGETS)}.",
            )
        code = int(request.wilaya_code)
        if code > MAX_MIZAN_WILAYA:
            return self._result(
                request,
                sufficient_data=False,
                prediction_status="insufficient_data",
                message=f"Wilaya {request.wilaya_code} is not covered (MIZAN has wilayas 01-58).",
            )
        row = self._rows().get((code, request.period))
        if row is None:
            yms = sorted({ym for _, ym in self._rows()})
            return self._result(
                request,
                sufficient_data=False,
                prediction_status="insufficient_data",
                message=f"No forecast for {request.period}; horizon is {yms[0]} to {yms[-1]}.",
            )
        return self._result(
            request,
            sufficient_data=True,
            prediction_status="ok",
            predicted_value=round(float(row[col[0]]), 6),
            unit=col[1],
            sample_count=1,
            percentile_basis="mizan_lstm_precomputed",
            message=NOTE,
        )
