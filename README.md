# TADBIR Backend


vercel link : https://tadbir-aklh.vercel.app/

Backend for TADBIR, a decision support platform for national water resources in Algeria.
It covers the 69 wilayas, monthly water-balance simulation, scenarios, water-allocation
comparison, human decision recording, CSV dataset import, and an optional AI adapter.

> **All demo data is SIMULATED.** No real Algerian water measurements are bundled.

## Stack
Python 3.12+ (developed on 3.14), FastAPI, Pydantic v2, SQLAlchemy 2, SQLite, pandas, pytest.

## Run
```bash
cd backend
source .venv/bin/activate
pip install -e .            # or install the dependencies listed in pyproject.toml
uvicorn app.main:app --reload --port 8000
```
- Health check: `GET http://127.0.0.1:8000/health`
- Interactive docs: `http://127.0.0.1:8000/docs`

## Test
```bash
.venv/bin/pytest -v
```

## Architecture
`API routes -> services -> domain modules -> persistence`

- Routes only parse requests and return schemas.
- Domain modules (accounting, allocation, simulation, demand) are pure logic with no HTTP or DB dependency.
- Persistence uses SQLAlchemy repositories.

See `docs/api-contract.md`, `docs/csv-schema.md`, `docs/data-sources.md`, `docs/model-card.md`, `docs/demo-script.md`.
Contract artifacts: `contracts/openapi.json` and `contracts/examples/`.

## Domain rules
- Wilaya codes are strings `"01"` to `"69"`.
- Sectors: `industry`, `services`, `agriculture`. Domestic demand maps to `services` (provisional).
- Canonical unit: Mm3, base time step: monthly.
- Status: `OBSERVED`, `ESTIMATED`, `SIMULATED`, `FORECAST`. Quality: `high`, `medium`, `low`, `unknown`.
- Missing data stays missing.
- The AI adapter is optional and never modifies the water balance, allocation, or decisions.

## Error format
```json
{"error": {"code": "VALIDATION_ERROR", "message": "Invalid wilaya code",
           "details": [{"field": "wilaya_code", "issue": "not one of 01-69"}]}}
```

## Assumptions
- No authentication (MVP).
- SQLite as the database.
- Optimized allocation: see `docs/api-contract.md` for the methods actually exposed.
