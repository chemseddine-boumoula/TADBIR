"""Pure demand normalization, percentage adjustment, and aggregation helpers."""

from app.core.constants import PROVISIONAL_SECTOR_ALIASES, Sector


def normalize_sector_name(raw_sector: str) -> Sector:
    """Normalize a sector string into a canonical Sector enum.

    Domestic demand is provisionally mapped to 'services'.
    """
    cleaned = raw_sector.strip().lower()
    if cleaned in PROVISIONAL_SECTOR_ALIASES:
        return PROVISIONAL_SECTOR_ALIASES[cleaned]
    try:
        return Sector(cleaned)
    except ValueError as exc:
        raise ValueError(
            f"Unsupported sector '{raw_sector}'; allowed: industry, services, agriculture (or domestic)"
        ) from exc


def apply_sector_pct_changes(
    baseline_by_sector: dict[str, float] | None,
    pct_changes: dict[str, float],
) -> dict[str, float] | None:
    """Apply percentage adjustments to each canonical sector, preserving missing baseline."""
    if baseline_by_sector is None:
        return None

    adjusted: dict[str, float] = {}
    for sector in Sector:
        base_val = baseline_by_sector.get(sector.value, 0.0)
        if base_val < 0.0:
            raise ValueError(f"Baseline demand for {sector.value} cannot be negative")
        pct = pct_changes.get(sector.value, 0.0)
        if pct < -100.0:
            raise ValueError(f"Percentage change for {sector.value} cannot be below -100%")
        adjusted[sector.value] = round(max(0.0, base_val * (1.0 + pct / 100.0)), 6)
    return adjusted
