"""Date and relative duration parsing for ledger time windows."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

_RELATIVE_RE = re.compile(r"^\s*(\d+)\s*([hdwm])\s*$", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class TimeWindow:
    """Resolved inclusive UTC/timezone-aware time window."""

    since: datetime
    until: datetime


def _ensure_aware(dt: datetime, default_tz: timezone) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=default_tz)
    return dt


def parse_timestamp_spec(
    spec: str,
    *,
    now: datetime | None = None,
    end_of_day: bool = False,
) -> datetime:
    """Parse a relative duration, keyword, or ISO-8601 date/timestamp.

    Supported formats:
    - Relative durations: ``24h``, ``7d``, ``2w``, ``1m`` (30 days)
    - Keywords: ``now``, ``today``, ``yesterday``, ``this-week``, ``last-week``
    - ISO-8601 dates: ``YYYY-MM-DD``
    - ISO-8601 timestamps: ``YYYY-MM-DDTHH:MM:SS[Z|+HH:MM]``
    """
    raw = spec.strip()
    if not raw:
        raise ValueError("Time specification cannot be empty.")

    ref = now if now is not None else datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    tz = ref.tzinfo

    lowered = raw.lower()
    if lowered == "now":
        return ref

    if lowered == "today":
        t = time(23, 59, 59) if end_of_day else time(0, 0, 0)
        return datetime.combine(ref.date(), t, tzinfo=tz)

    if lowered == "yesterday":
        day = ref.date() - timedelta(days=1)
        t = time(23, 59, 59) if end_of_day else time(0, 0, 0)
        return datetime.combine(day, t, tzinfo=tz)

    if lowered == "this-week":
        monday = ref.date() - timedelta(days=ref.weekday())
        return datetime.combine(monday, time(0, 0, 0), tzinfo=tz)

    if lowered == "last-week":
        this_monday = ref.date() - timedelta(days=ref.weekday())
        if end_of_day:
            last_sunday = this_monday - timedelta(days=1)
            return datetime.combine(last_sunday, time(23, 59, 59), tzinfo=tz)
        last_monday = this_monday - timedelta(days=7)
        return datetime.combine(last_monday, time(0, 0, 0), tzinfo=tz)

    rel = _RELATIVE_RE.match(raw)
    if rel:
        amount = int(rel.group(1))
        unit = rel.group(2).lower()
        if amount <= 0:
            raise ValueError(f"Relative duration must be positive: {spec!r}")
        if unit == "h":
            return ref - timedelta(hours=amount)
        if unit == "d":
            return ref - timedelta(days=amount)
        if unit == "w":
            return ref - timedelta(weeks=amount)
        if unit == "m":
            return ref - timedelta(days=30 * amount)

    if _ISO_DATE_RE.match(raw):
        try:
            year, month, day = (int(part) for part in raw.split("-"))
            t = time(23, 59, 59) if end_of_day else time(0, 0, 0)
            return datetime(year, month, day, t.hour, t.minute, t.second, tzinfo=tz)
        except ValueError as exc:
            raise ValueError(f"Invalid calendar date: {spec!r}") from exc

    iso_candidate = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        parsed = datetime.fromisoformat(iso_candidate)
    except ValueError as exc:
        raise ValueError(
            f"Unsupported time specification {spec!r}. Use relative syntax like "
            "'7d', '24h', '2w', keywords ('today', 'yesterday', 'this-week', "
            "'last-week'), or ISO-8601 dates ('2026-12-01')."
        ) from exc

    return _ensure_aware(parsed, tz if isinstance(tz, timezone) else timezone.utc)


def resolve_time_window(
    since: str,
    until: str | None = None,
    *,
    now: datetime | None = None,
) -> TimeWindow:
    """Resolve ``since`` and ``until`` specifications into a validated ``TimeWindow``."""
    ref = now if now is not None else datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)

    since_dt = parse_timestamp_spec(since, now=ref, end_of_day=False)
    if until is None:
        if since.strip().lower() == "last-week":
            until_dt = parse_timestamp_spec("last-week", now=ref, end_of_day=True)
        else:
            until_dt = ref
    else:
        until_dt = parse_timestamp_spec(until, now=ref, end_of_day=True)

    if since_dt > until_dt:
        raise ValueError(
            f"Start of window (--since={since_dt.isoformat()}) is after end "
            f"(--until={until_dt.isoformat()})."
        )

    return TimeWindow(since=since_dt, until=until_dt)
