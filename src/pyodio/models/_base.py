"""Parsing helpers shared by the models."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def _parse_datetime(value: Any) -> datetime | None:
    """Parse an RFC3339 timestamp, returning None on absence or garbage."""
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _millis_to_datetime(value: Any) -> datetime | None:
    """Convert unix milliseconds (as emitted by SSE envelopes) to datetime."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    return datetime.fromtimestamp(value / 1000, tz=UTC)
