# Demo Script (5 minutes)

1. Start: `uvicorn app.main:app --port 8000`, open `/docs`.
2. `GET /health`: service and database `ok`.
3. `GET /api/v1/overview?layer=coverage`: national view.
4. `GET /api/v1/wilayas/16`: wilaya profile. Then `/wilayas/99` to show the unified error format.
5. `POST /api/v1/scenarios` with `contracts/examples/scenario_create.json`, then `/scenarios/{id}/run`.
6. `POST /api/v1/allocations/compare` with `allocation_compare.json`: compare methods, show coverage and unmet demand.
7. `POST /api/v1/decisions` with `decision_create.json`, then `GET /decisions?wilaya=16`.
8. Upload `sector_demand_sample.csv`, stage it, review validation, then import.
9. `GET /api/v1/ai/model`: show that the system works without AI.

Reminder: all demo data is SIMULATED.
