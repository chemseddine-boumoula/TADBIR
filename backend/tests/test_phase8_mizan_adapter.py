"""Tests for the MIZAN precomputed-forecast adapter."""

from datetime import date

from app.ai.adapter import AdapterPredictionRequest
from app.ai.mizan_adapter import MizanAdapter

CSV = "data/mizan/wilaya_timeline_forecast_ordered.csv"


def _req(code="01", target="wai", period="2027-03"):
    y, m = map(int, period.split("-"))
    return AdapterPredictionRequest(
        wilaya_code=code, target_variable=target, period=period,
        period_start=date(y, m, 1), period_end=date(y, m, 28), historical_series=(),
    )


def test_ok_prediction_is_forecast_low_quality():
    out = MizanAdapter(csv_path=CSV).predict(_req())
    assert out.prediction_status == "ok" and out.predicted_value is not None
    assert out.status.value == "FORECAST" and out.quality.value == "low"
    assert out.unit == "index"


def test_crisis_probability_in_range():
    out = MizanAdapter(csv_path=CSV).predict(_req(target="crisis_probability"))
    assert 0.0 <= out.predicted_value <= 1.0 and out.unit == "probability"


def test_uncovered_wilaya_and_period_are_explicit():
    a = MizanAdapter(csv_path=CSV)
    assert a.predict(_req(code="60")).prediction_status == "insufficient_data"
    assert a.predict(_req(period="2026-03")).prediction_status == "insufficient_data"


def test_missing_file_is_unavailable():
    out = MizanAdapter(csv_path="nope.csv").predict(_req())
    assert out.prediction_status == "adapter_unavailable" and out.predicted_value is None
