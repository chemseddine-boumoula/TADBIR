# Data Sources

- **Wilaya catalog:** the 69 wilayas with string codes `01`-`69`.
- **Demo dataset `tadbir_demo_sim_v1`:** generated for demonstration. Every record is **SIMULATED**.
- **Geometry:** a documented placeholder unless a real GeoJSON is added to `data/`.
- **Real measurements:** none are bundled and none are fabricated. Real data enters only through CSV import with its own `source_note`, `status`, and `quality`.

Every measurement keeps: value, unit, period_start, period_end, status, source_id, quality.
