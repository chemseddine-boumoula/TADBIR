# API Contract

Business routes live under `/api/v1`. `GET /health` is at the root.
The machine-readable contract is `contracts/openapi.json`; payload examples are in `contracts/examples/`.

## Endpoints
| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Service and database readiness |
| GET | `/api/v1/overview?layer=coverage` | National overview |
| GET | `/api/v1/wilayas` | List wilayas |
| GET | `/api/v1/wilayas/{code}` | Wilaya profile (`code` is a string, e.g. `16`) |
| GET | `/api/v1/geo/wilayas` | Wilaya geometry (placeholder if no real GeoJSON) |
| GET | `/api/v1/assets?wilaya=16&role=hosted\|serves` | Water assets |
| GET | `/api/v1/demand?wilaya=16&from=2024-01&to=2024-12` | Sector demand |
| GET | `/api/v1/observations?asset_id=...&variable=storage` | Observations |
| POST | `/api/v1/scenarios` | Create scenario |
| POST | `/api/v1/scenarios/{scenario_id}/run` | Run scenario |
| GET | `/api/v1/scenarios/{scenario_id}` | Scenario and results |
| POST | `/api/v1/allocations/compare` | Compare allocation methods |
| GET | `/api/v1/allocations/{run_id}` | Stored allocation run |
| POST | `/api/v1/decisions` | Record a human decision |
| GET | `/api/v1/decisions?wilaya=16` | List decisions |
| GET | `/api/v1/decisions/{decision_id}` | One decision |
| POST | `/api/v1/datasets/upload` | Upload CSV |
| POST | `/api/v1/datasets/{dataset_id}/stage` | Validate and stage rows |
| POST | `/api/v1/datasets/{dataset_id}/import` | Confirm import |
| GET | `/api/v1/datasets` | List datasets |
| GET | `/api/v1/datasets/{dataset_id}` | Dataset details |
| GET | `/api/v1/ai/model` | Model card and availability |
| POST | `/api/v1/ai/predict` | Prediction (verify it is present in `openapi.json`) |

## Allocation
Methods compared: proportional and strict-priority. Each returns delivered volume per sector,
coverage %, unmet demand, worst-served coverage, binding constraints, and supply total.
Allocation never exceeds available supply and is deterministic.
Verify in `contracts/openapi.json` whether an optimized method is exposed.

## Errors
Every error uses the unified envelope shown in `README.md` with the matching HTTP status.
