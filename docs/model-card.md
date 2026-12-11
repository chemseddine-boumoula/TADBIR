# Model Card: BaselineAdapter

- **Interface:** abstract `ModelAdapter` with `is_available()`, `describe()`, `predict(request)`.
- **Baseline:** historical monthly percentiles, computed only when enough stored data exists.
  If data is insufficient it returns an explicit "insufficient data" result and never invents values.
- **Endpoints:** `GET /api/v1/ai/model`, `POST /api/v1/ai/predict`.
- **Inference log:** stored in `ModelInference`.

## Boundaries
AI output may enter a scenario only as an optional input. It never modifies the water balance,
bypasses CSV validation, performs allocation, or makes final decisions. The system works with
no adapter available.

## Limitations
Statistical baseline only, no learned model. Quality depends on the imported history.
