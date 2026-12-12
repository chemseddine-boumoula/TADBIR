# CSV Schema

## Canonical schema
`wilaya_code, period, variable, value, unit, asset_id, status, source_note`

## Sector demand sample (`contracts/examples/sector_demand_sample.csv`)
Columns: `wilaya_code, period, sector, value, unit, status, source_note`

- `wilaya_code`: string `01`-`69`
- `period`: `YYYY-MM`
- `sector`: `industry`, `services`, `agriculture`. `domestic` maps to `services`.
- `unit`: `Mm3`, `m3`, `hm3`. Converted to Mm3; the original value and unit are preserved.
- `status`: `OBSERVED`, `ESTIMATED`, `SIMULATED`, `FORECAST`
- Example sample data must use `SIMULATED`.

## Categories
`sector_demand` and `reservoir_observation`.

## Pipeline
1. `POST /datasets/upload`
2. `POST /datasets/{id}/stage`: validation, rows go to staging
3. `POST /datasets/{id}/import`: explicit confirmation

Uploaded datasets never overwrite project datasets.

## Validation order
1. File type and size
2. Encoding and delimiter
3. Header validation
4. Column mapping
5. Wilaya code validation
6. Period parsing and continuity
7. Unit validation
8. Negative value detection
9. Duplicate detection
10. Missing-value handling (missing stays missing)
