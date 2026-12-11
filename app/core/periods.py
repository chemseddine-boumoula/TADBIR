"""Pure monthly calendar helpers for YYYY-MM period parsing and iteration."""

import calendar
import re
from datetime import date

_YYYY_MM_RE = re.compile(r"^(\d{4})-(\d{2})$")


def parse_year_month(value: str) -> tuple[date, date]:
    """Parse a 'YYYY-MM' string into inclusive (period_start, period_end) dates."""
    if not isinstance(value, str):
        raise ValueError("Period must be a string in 'YYYY-MM' format")
    match = _YYYY_MM_RE.match(value.strip())
    if not match:
        raise ValueError(f"Invalid period '{value}'; expected 'YYYY-MM'")
    year = int(match.group(1))
    month = int(match.group(2))
    if month < 1 or month > 12:
        raise ValueError(f"Invalid month '{month}' in period '{value}'")
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def format_year_month(d: date) -> str:
    """Format a date as 'YYYY-MM'."""
    return f"{d.year:04d}-{d.month:02d}"


def iter_months(period_start: date, period_end: date) -> list[tuple[date, date]]:
    """Return inclusive list of (month_start, month_end) tuples from start to end."""
    if period_end < period_start:
        raise ValueError("period_end must be greater than or equal to period_start")

    months: list[tuple[date, date]] = []
    year = period_start.year
    month = period_start.month
    while (year, month) <= (period_end.year, period_end.month):
        last_day = calendar.monthrange(year, month)[1]
        months.append((date(year, month, 1), date(year, month, last_day)))
        if month == 12:
            year += 1
            month = 1
        else:
            month += 1
    return months
