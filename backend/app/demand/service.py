"""Demand orchestration service."""

from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.core.constants import CANONICAL_VOLUME_UNIT, DataQuality, DataStatus, Sector, validate_wilaya_code
from app.core.errors import NotFoundError, ValidationError
from app.core.periods import format_year_month, iter_months, parse_year_month
from app.persistence.models import SectorDemand
from app.persistence.repositories import ResourceRepository, WilayaRepository
from app.schemas.common import SectorBreakdown
from app.schemas.demand import DemandPeriodItem, DemandResponse


def _parse_period_bound(raw: str | None, field_name: str) -> tuple[date, date] | None:
    if raw is None:
        return None
    try:
        return parse_year_month(raw)
    except ValueError as exc:
        raise ValidationError(
            message="Invalid period format",
            details=[{"field": field_name, "issue": str(exc)}],
        ) from exc


class DemandService:
    """Service providing monthly sectoral demand series per wilaya."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.wilaya_repo = WilayaRepository(db)
        self.resource_repo = ResourceRepository(db)

    def get_demand(
        self,
        *,
        wilaya: str,
        period_from: str | None = None,
        period_to: str | None = None,
    ) -> DemandResponse:
        """Retrieve monthly demand for a wilaya and optional YYYY-MM date range."""
        try:
            clean_wilaya = validate_wilaya_code(wilaya)
        except ValueError as exc:
            raise ValidationError(
                message="Invalid wilaya code",
                details=[{"field": "wilaya", "issue": str(exc)}],
            ) from exc

        if self.wilaya_repo.get_by_code(clean_wilaya) is None:
            raise NotFoundError(
                message=f"Wilaya {clean_wilaya} not found",
                details=[{"field": "wilaya", "issue": "wilaya not loaded in database"}],
            )

        start_bounds = _parse_period_bound(period_from, "from")
        end_bounds = _parse_period_bound(period_to, "to")

        p_start = start_bounds[0] if start_bounds else None
        p_end = end_bounds[1] if end_bounds else None

        if p_start is not None and p_end is not None and p_end < p_start:
            raise ValidationError(
                message="Invalid period range",
                details=[{"field": "to", "issue": "must be greater than or equal to 'from'"}],
            )

        rows = self.resource_repo.list_demands(
            wilaya_code=clean_wilaya,
            period_from=p_start,
            period_to=p_end,
        )

        grouped: dict[tuple[date, date], list[SectorDemand]] = defaultdict(list)
        for row in rows:
            grouped[(row.period_start, row.period_end)].append(row)

        if p_start is not None and p_end is not None:
            timeline = iter_months(p_start, p_end)
        else:
            timeline = sorted(grouped.keys())

        items: list[DemandPeriodItem] = []
        sector_accum = {s.value: 0.0 for s in Sector}
        any_present = False
        missing_count = 0
        all_badges: set[str] = set()

        for m_start, m_end in timeline:
            m_rows = grouped.get((m_start, m_end), [])
            label = format_year_month(m_start)
            if not m_rows:
                missing_count += 1
                items.append(
                    DemandPeriodItem(
                        period=label,
                        period_start=m_start,
                        period_end=m_end,
                        total_mm3=None,
                        unit=CANONICAL_VOLUME_UNIT,
                        by_sector=None,
                        status=None,
                        quality=None,
                        source_ids=[],
                        missing=True,
                    )
                )
                continue

            any_present = True
            month_sectors = {s.value: 0.0 for s in Sector}
            statuses: set[str] = set()
            qualities: set[str] = set()
            source_ids: set[int] = set()

            for r in m_rows:
                month_sectors[r.sector] = round(month_sectors.get(r.sector, 0.0) + r.value, 6)
                sector_accum[r.sector] = round(sector_accum.get(r.sector, 0.0) + r.value, 6)
                statuses.add(r.status)
                qualities.add(r.quality)
                source_ids.add(r.source_id)

            all_badges.update(statuses)
            m_total = round(sum(month_sectors.values()), 6)
            m_status = DataStatus(next(iter(statuses))) if len(statuses) == 1 else DataStatus.ESTIMATED
            m_quality = DataQuality(next(iter(qualities))) if len(qualities) == 1 else DataQuality.MEDIUM

            items.append(
                DemandPeriodItem(
                    period=label,
                    period_start=m_start,
                    period_end=m_end,
                    total_mm3=m_total,
                    unit=CANONICAL_VOLUME_UNIT,
                    by_sector=SectorBreakdown(**month_sectors),
                    status=m_status,
                    quality=m_quality,
                    source_ids=sorted(source_ids),
                    missing=False,
                )
            )

        total_mm3 = round(sum(sector_accum.values()), 6) if any_present else None
        sector_totals = SectorBreakdown(**sector_accum) if any_present else None

        return DemandResponse(
            wilaya_code=clean_wilaya,
            period_from=period_from,
            period_to=period_to,
            unit=CANONICAL_VOLUME_UNIT,
            total_mm3=total_mm3,
            sector_totals=sector_totals,
            months_count=len(items),
            missing_months_count=missing_count,
            status_badges=sorted(all_badges),
            items=items,
        )
