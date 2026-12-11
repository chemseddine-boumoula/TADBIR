"""Phase 6 tests: AI adapter interface, baseline percentiles, insufficient data, and unavailable fallback."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.adapter import AdapterPredictionRequest, ModelAdapter
from app.ai.baseline import BaselineAdapter
from app.core.config import get_settings
from app.core.constants import DataQuality, DataStatus
from app.persistence.models import ModelInference
from app.schemas import ModelCard, ModelPrediction


def test_model_adapter_is_abstract() -> None:
    with pytest.raises(TypeError):
        ModelAdapter()  # type: ignore[abstract]


def test_baseline_adapter_percentiles_and_insufficient_data() -> None:
    adapter = BaselineAdapter(available=True, min_samples=3)
    card = adapter.describe()
    assert isinstance(card, ModelCard)
    assert card.available is True
    assert card.status == "ready"

    # 1. Same-calendar-month percentiles (>= 3 observations for July)
    same_month_series = (
        (date(2021, 7, 1), 10.0),
        (date(2022, 7, 1), 20.0),
        (date(2023, 7, 1), 30.0),
        (date(2024, 7, 1), 40.0),
        (date(2024, 1, 1), 99.0),  # different month ignored when >=3 July points exist
    )
    pred_same = adapter.predict(
        AdapterPredictionRequest(
            wilaya_code="35",
            target_variable="inflow",
            period="2025-07",
            period_start=date(2025, 7, 1),
            period_end=date(2025, 7, 31),
            historical_series=same_month_series,
        )
    )
    assert isinstance(pred_same, ModelPrediction)
    assert pred_same.sufficient_data is True
    assert pred_same.prediction_status == "ok"
    assert pred_same.percentile_basis == "same_calendar_month"
    assert pred_same.sample_count == 4
    assert pred_same.lower_bound == pytest.approx(17.5)
    assert pred_same.predicted_value == pytest.approx(25.0)
    assert pred_same.upper_bound == pytest.approx(32.5)
    assert pred_same.status == DataStatus.FORECAST
    assert pred_same.quality == DataQuality.MEDIUM

    # 2. All-historical-months fallback (< 3 July points, >= 3 total points)
    all_month_series = (
        (date(2024, 1, 1), 12.0),
        (date(2024, 2, 1), 14.0),
        (date(2024, 3, 1), 18.0),
        (date(2024, 7, 1), 20.0),
    )
    pred_all = adapter.predict(
        AdapterPredictionRequest(
            wilaya_code="35",
            target_variable="inflow",
            period="2025-07",
            period_start=date(2025, 7, 1),
            period_end=date(2025, 7, 31),
            historical_series=all_month_series,
        )
    )
    assert pred_all.sufficient_data is True
    assert pred_all.prediction_status == "ok"
    assert pred_all.percentile_basis == "all_historical_months"
    assert pred_all.sample_count == 4
    assert pred_all.lower_bound <= pred_all.predicted_value <= pred_all.upper_bound
    assert pred_all.quality == DataQuality.LOW

    # 3. Insufficient data (< 3 points): explicit insufficient_data, never fabricated
    pred_sparse = adapter.predict(
        AdapterPredictionRequest(
            wilaya_code="69",
            target_variable="demand",
            period="2025-07",
            period_start=date(2025, 7, 1),
            period_end=date(2025, 7, 31),
            historical_series=((date(2024, 1, 1), 5.0), (date(2024, 2, 1), 6.0)),
        )
    )
    assert pred_sparse.adapter_available is True
    assert pred_sparse.sufficient_data is False
    assert pred_sparse.prediction_status == "insufficient_data"
    assert pred_sparse.predicted_value is None
    assert pred_sparse.lower_bound is None
    assert pred_sparse.upper_bound is None
    assert "insufficient data" in (pred_sparse.message or "").lower()

    # 4. Unavailable adapter returns explicit fallback without fabricating values
    unavail = BaselineAdapter(available=False)
    assert unavail.is_available() is False
    assert unavail.describe().available is False
    pred_unavail = unavail.predict(
        AdapterPredictionRequest(
            wilaya_code="35",
            target_variable="inflow",
            period="2025-07",
            period_start=date(2025, 7, 1),
            period_end=date(2025, 7, 31),
            historical_series=same_month_series,
        )
    )
    assert pred_unavail.adapter_available is False
    assert pred_unavail.sufficient_data is False
    assert pred_unavail.prediction_status == "adapter_unavailable"
    assert pred_unavail.predicted_value is None


def test_ai_unavailable_fallback_and_system_stays_operational(
    seeded_client: TestClient,
    seeded_db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "ai_enabled", False)

    # 1. GET /api/v1/ai/model reports unavailable cleanly
    card_resp = seeded_client.get("/api/v1/ai/model")
    assert card_resp.status_code == 200
    card = card_resp.json()
    assert card["available"] is False
    assert card["status"] == "unavailable"

    # 2. POST /api/v1/ai/predict persists ModelInference with adapter_available=False, predicted_value=None
    pred_resp = seeded_client.post(
        "/api/v1/ai/predict",
        json={
            "wilaya_code": "16",
            "target_variable": "demand",
            "period": "2025-01",
        },
    )
    assert pred_resp.status_code == 200
    pred_body = pred_resp.json()
    assert pred_body["adapter_available"] is False
    assert pred_body["sufficient_data"] is False
    assert pred_body["prediction_status"] == "adapter_unavailable"
    assert pred_body["predicted_value"] is None
    inf_id = pred_body["inference_id"]
    assert inf_id is not None

    persisted = seeded_db.get(ModelInference, inf_id)
    assert persisted is not None
    assert persisted.adapter_available is False
    assert persisted.predicted_value is None

    # 3. Scenarios stay 100% operational without AI and with unavailable AI inference
    scen_no_ai = seeded_client.post(
        "/api/v1/scenarios",
        json={
            "name": "No AI Baseline",
            "scope_type": "wilaya",
            "wilaya_codes": ["16"],
            "period_from": "2024-01",
            "period_to": "2024-03",
        },
    )
    assert scen_no_ai.status_code == 201
    run_no_ai = seeded_client.post(f"/api/v1/scenarios/{scen_no_ai.json()['id']}/run")
    assert run_no_ai.status_code == 200

    scen_unavail_ai = seeded_client.post(
        "/api/v1/scenarios",
        json={
            "name": "Unavailable AI Reference",
            "scope_type": "wilaya",
            "wilaya_codes": ["16"],
            "period_from": "2024-01",
            "period_to": "2024-03",
            "ai_inference_id": inf_id,
        },
    )
    assert scen_unavail_ai.status_code == 201
    run_unavail_ai = seeded_client.post(f"/api/v1/scenarios/{scen_unavail_ai.json()['id']}/run")
    assert run_unavail_ai.status_code == 200
    # Unavailable AI adds 0 exogenous delta, matching the non-AI scenario identically
    assert run_unavail_ai.json()["results"]["scenario"]["total_supply_mm3"] == pytest.approx(
        run_no_ai.json()["results"]["scenario"]["total_supply_mm3"]
    )


def test_ai_enabled_predictions_missing_data_and_error_envelopes(
    seeded_client: TestClient,
    seeded_db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "ai_enabled", True)

    card_resp = seeded_client.get("/api/v1/ai/model")
    assert card_resp.status_code == 200
    assert card_resp.json()["available"] is True
    assert card_resp.json()["status"] == "ready"

    # 1. Demand forecast for seeded wilaya '16' (12 months of 2024 history)
    dem_pred = seeded_client.post(
        "/api/v1/ai/predict",
        json={
            "wilaya_code": "16",
            "target_variable": "demand",
            "period": "2025-01",
        },
    )
    assert dem_pred.status_code == 200
    dem_body = dem_pred.json()
    assert dem_body["adapter_available"] is True
    assert dem_body["sufficient_data"] is True
    assert dem_body["prediction_status"] == "ok"
    assert dem_body["sample_count"] == 12
    assert dem_body["lower_bound"] <= dem_body["predicted_value"] <= dem_body["upper_bound"]
    assert dem_body["status"] == "FORECAST"

    # 2. Inflow forecast for reservoir-served wilaya '35'
    inf_pred = seeded_client.post(
        "/api/v1/ai/predict",
        json={
            "wilaya_code": "35",
            "target_variable": "inflow",
            "period": "2025-01",
        },
    )
    assert inf_pred.status_code == 200
    inf_body = inf_pred.json()
    assert inf_body["sufficient_data"] is True
    assert inf_body["predicted_value"] > 0
    inflow_inf_id = inf_body["inference_id"]
    assert seeded_db.get(ModelInference, inflow_inf_id) is not None

    # 3. Missing-data wilaya ('69') returns explicit insufficient_data, never fabricates 0
    miss_pred = seeded_client.post(
        "/api/v1/ai/predict",
        json={
            "wilaya_code": "69",
            "target_variable": "demand",
            "period": "2025-01",
        },
    )
    assert miss_pred.status_code == 200
    miss_body = miss_pred.json()
    assert miss_body["adapter_available"] is True
    assert miss_body["sufficient_data"] is False
    assert miss_body["prediction_status"] == "insufficient_data"
    assert miss_body["predicted_value"] is None
    assert miss_body["lower_bound"] is None
    assert miss_body["upper_bound"] is None
    assert "insufficient data" in miss_body["message"].lower()

    # 4. Optional exogenous scenario input using persisted ModelInference
    base_scen = seeded_client.post(
        "/api/v1/scenarios",
        json={
            "name": "W35 Without AI",
            "scope_type": "wilaya",
            "wilaya_codes": ["35"],
            "period_from": "2024-01",
            "period_to": "2024-03",
        },
    ).json()["id"]
    ai_scen = seeded_client.post(
        "/api/v1/scenarios",
        json={
            "name": "W35 With Exogenous AI Inflow",
            "scope_type": "wilaya",
            "wilaya_codes": ["35"],
            "period_from": "2024-01",
            "period_to": "2024-03",
            "ai_inference_id": inflow_inf_id,
        },
    ).json()["id"]
    r_base = seeded_client.post(f"/api/v1/scenarios/{base_scen}/run").json()
    r_ai = seeded_client.post(f"/api/v1/scenarios/{ai_scen}/run").json()
    assert (
        r_ai["results"]["scenario"]["total_supply_mm3"]
        > r_base["results"]["scenario"]["total_supply_mm3"]
    )
    assert r_ai["ai_inference_id"] == inflow_inf_id

    # 5. Unified error envelope checks (422 and 404)
    bad_target = seeded_client.post(
        "/api/v1/ai/predict",
        json={
            "wilaya_code": "16",
            "target_variable": "invalid_metric",
            "period": "2025-01",
        },
    )
    assert bad_target.status_code == 422
    assert bad_target.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_period = seeded_client.post(
        "/api/v1/ai/predict",
        json={
            "wilaya_code": "16",
            "target_variable": "demand",
            "period": "2025-13",
        },
    )
    assert bad_period.status_code == 422
    assert bad_period.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_dataset = seeded_client.post(
        "/api/v1/ai/predict",
        json={
            "wilaya_code": "16",
            "target_variable": "demand",
            "period": "2025-01",
            "dataset_file_id": 99999,
        },
    )
    assert bad_dataset.status_code == 404
    assert bad_dataset.json()["error"]["code"] == "NOT_FOUND"
