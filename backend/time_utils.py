"""
E-Call / CDC timestamp parsing and Germany local-time <-> UTC conversion.
EDAG Holding Sdn Bhd - FYP Adib Syahmi 2023114045
"""

import re
from datetime import datetime, timedelta
from typing import Optional

from dateutil import parser as date_parser

_TZ_SUFFIX_RE = re.compile(r"\s*\b(CEST|CET|UTC|GMT)\b\s*$", re.IGNORECASE)


def parse_datetime_string(raw: str) -> Optional[datetime]:
    """Parse a free-text date/time string into a naive datetime.

    Any trailing timezone abbreviation (CET/CEST/UTC/GMT) is stripped first —
    the offset is derived separately from the EU daylight-saving calendar
    rather than trusted from user-typed text. Returns None if unparsable.
    """
    if not raw or raw.strip().upper() in ("", "N/A"):
        return None
    cleaned = _TZ_SUFFIX_RE.sub("", raw.strip())
    try:
        return date_parser.parse(cleaned)
    except (ValueError, OverflowError):
        return None


def _last_sunday(year: int, month: int) -> datetime:
    """Last Sunday of the given month, at 00:00."""
    next_month = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)
    last_day = next_month - timedelta(days=1)
    offset = (last_day.weekday() - 6) % 7  # Monday=0 ... Sunday=6
    return last_day - timedelta(days=offset)


def is_german_dst(dt: datetime) -> bool:
    """EU-wide rule: DST (CEST, UTC+2) runs from the last Sunday of March at
    01:00 UTC (02:00 CET) to the last Sunday of October at 01:00 UTC
    (03:00 CEST). Otherwise standard time (CET, UTC+1) applies."""
    dst_start = _last_sunday(dt.year, 3).replace(hour=2)
    dst_end = _last_sunday(dt.year, 10).replace(hour=3)
    return dst_start <= dt < dst_end


def german_local_to_utc(dt_local: datetime) -> datetime:
    """Convert a naive Germany-local datetime to naive UTC, auto-detecting
    CET (UTC+1) vs CEST (UTC+2) from the EU daylight-saving calendar."""
    offset_hours = 2 if is_german_dst(dt_local) else 1
    return dt_local - timedelta(hours=offset_hours)


def gap_seconds(dt_a: Optional[datetime], dt_b: Optional[datetime]) -> Optional[float]:
    if dt_a is None or dt_b is None:
        return None
    return abs((dt_a - dt_b).total_seconds())


def format_dt(dt: Optional[datetime]) -> str:
    if dt is None:
        return "N/A"
    return f"{dt.day} {dt.strftime('%B, %Y @ %I:%M:%S %p')}"


def extract_tz_abbr(raw: str) -> str:
    """Return the timezone abbreviation (CEST/CET/UTC/GMT) found in a string, or ''."""
    if not raw:
        return ""
    m = re.search(r"\b(CEST|CET|UTC|GMT)\b", raw, re.IGNORECASE)
    return m.group(1).upper() if m else ""


def format_local(dt: Optional[datetime], tz: str = "") -> str:
    """Format a naive local datetime in 24-hour style with its timezone label,
    e.g. '10 June, 2026 @ 20:35:55 CEST'."""
    if dt is None:
        return "N/A"
    base = f"{dt.day} {dt.strftime('%B, %Y @ %H:%M:%S')}"
    return f"{base} {tz}".strip()
