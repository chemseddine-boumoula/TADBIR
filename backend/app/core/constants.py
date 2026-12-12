"""Core domain constants, enums, and primitive validators."""

from enum import StrEnum

VALID_WILAYA_CODES: tuple[str, ...] = tuple(f"{i:02d}" for i in range(1, 70))
VALID_WILAYA_CODE_SET: frozenset[str] = frozenset(VALID_WILAYA_CODES)

CANONICAL_VOLUME_UNIT = "Mm3"
ACCEPTED_VOLUME_UNITS: tuple[str, ...] = ("Mm3", "m3", "hm3")

# 1 Mm3 = 10^6 m3; 1 hm3 = (100 m)^3 = 10^6 m3 = 1 Mm3
VOLUME_TO_MM3_FACTOR: dict[str, float] = {
    "Mm3": 1.0,
    "hm3": 1.0,
    "m3": 1e-6,
}


class DataStatus(StrEnum):
    """Provenance status of a water measurement or simulation output."""

    OBSERVED = "OBSERVED"
    ESTIMATED = "ESTIMATED"
    SIMULATED = "SIMULATED"
    FORECAST = "FORECAST"


class DataQuality(StrEnum):
    """Quality indicator for measurements and model outputs."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


class Sector(StrEnum):
    """Strict canonical demand sectors."""

    INDUSTRY = "industry"
    SERVICES = "services"
    AGRICULTURE = "agriculture"


PROVISIONAL_SECTOR_ALIASES: dict[str, Sector] = {
    "domestic": Sector.SERVICES,
}


class InflowCase(StrEnum):
    """Hydrological inflow regimes for scenario runs."""

    LOW = "low"
    CENTRAL = "central"
    HIGH = "high"


class AllocationMethod(StrEnum):
    """Supported deterministic allocation strategies."""

    PROPORTIONAL = "proportional"
    STRICT_PRIORITY = "strict_priority"
    OPTIMIZED = "optimized"


class CsvCategory(StrEnum):
    """Supported CSV import dataset categories."""

    SECTOR_DEMAND = "sector_demand"
    RESERVOIR_OBSERVATION = "reservoir_observation"


def validate_wilaya_code(value: object) -> str:
    """Validate that a wilaya code is strictly a two-digit string in '01'..'69'."""
    if not isinstance(value, str):
        raise ValueError("must be a string in '01'-'69', never an integer")
    if value not in VALID_WILAYA_CODE_SET:
        raise ValueError("not one of 01-69")
    return value
