"""Tests for relative and absolute time window parsing."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from git_standup_ledger.timewindow import parse_timestamp_spec, resolve_time_window

FIXED_NOW = datetime(2026, 12, 16, 15, 30, 0, tzinfo=timezone.utc)  # Wednesday


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        ("24h", datetime(2026, 12, 15, 15, 30, 0, tzinfo=timezone.utc)),
        ("7d", datetime(2026, 12, 9, 15, 30, 0, tzinfo=timezone.utc)),
        ("2w", datetime(2026, 12, 2, 15, 30, 0, tzinfo=timezone.utc)),
        ("1m", datetime(2026, 11, 16, 15, 30, 0, tzinfo=timezone.utc)),
        ("today", datetime(2026, 12, 16, 0, 0, 0, tzinfo=timezone.utc)),
        ("yesterday", datetime(2026, 12, 15, 0, 0, 0, tzinfo=timezone.utc)),
        ("this-week", datetime(2026, 12, 14, 0, 0, 0, tzinfo=timezone.utc)),
        ("2026-12-01", datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)),
        ("2026-12-01T08:15:00Z", datetime(2026, 12, 1, 8, 15, 0, tzinfo=timezone.utc)),
    ],
)
def test_parse_timestamp_spec_valid(spec: str, expected: datetime) -> None:
    assert parse_timestamp_spec(spec, now=FIXED_NOW) == expected


def test_resolve_last_week_sets_sunday_end() -> None:
    window = resolve_time_window("last-week", now=FIXED_NOW)
    assert window.since == datetime(2026, 12, 7, 0, 0, 0, tzinfo=timezone.utc)
    assert window.until == datetime(2026, 12, 13, 23, 59, 59, tzinfo=timezone.utc)


def test_resolve_date_until_uses_end_of_day() -> None:
    window = resolve_time_window("2026-12-01", "2026-12-05", now=FIXED_NOW)
    assert window.since == datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
    assert window.until == datetime(2026, 12, 5, 23, 59, 59, tzinfo=timezone.utc)


@pytest.mark.parametrize("bad_spec", ["", "0d", "soon", "2026-02-30", "10x"])
def test_parse_timestamp_spec_rejects_invalid_values(bad_spec: str) -> None:
    with pytest.raises(ValueError):
        parse_timestamp_spec(bad_spec, now=FIXED_NOW)


def test_resolve_time_window_rejects_inverted_bounds() -> None:
    with pytest.raises(ValueError, match="is after end"):
        resolve_time_window("2026-12-10", "2026-12-05", now=FIXED_NOW)
