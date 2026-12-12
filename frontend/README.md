# TADBIR frontend

Next.js (App Router) + TypeScript + Tailwind + TanStack Query + MapLibre + Recharts.
Lives in `/frontend`; the Python backend stays at the repo root.

## Run
```bash
# 1. backend (repo root)
pip install -e .
uvicorn app.main:app --port 8000

# 2. frontend
cd frontend
cp .env.example .env.local     # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev                    # or: npm run build && npm start
```

## Environment
- `NEXT_PUBLIC_API_URL` – backend origin (the client appends `/api/v1`).
- `NEXT_PUBLIC_USE_MOCKS` – `false` = real backend, `true` = clearly labelled illustrative fixtures.

## Authentication
This login gates the **web UI only**. The backend API currently has **no authentication**, so do not expose the backend publicly as is.

Set `ADMIN_USERNAME`, `ADMIN_PASSWORD` and `AUTH_SECRET` (32+ characters) in `.env.local`. The login rate limit is in memory and per instance.

## Notes
- All API calls are in `lib/api.ts` (single typed client) + `lib/hooks.ts` (TanStack Query).
- Shared URL state: `?wilaya=16|all&scenario=<id>` (no scenario = baseline).
- Boundaries: `public/geo/wilayas.geojson` (69 polygons, validated: 69 unique codes). Provenance/licence must be recorded in `docs/data-sources.md`.
- Fonts are self-hosted (`@fontsource`), so the app works offline.
- Allocation numbers come only from `POST /allocations/compare`; the frontend never calculates them.
