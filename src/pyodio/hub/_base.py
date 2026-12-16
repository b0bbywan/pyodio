"""Building blocks shared by the hub domains: change kinds, notifier, entity map."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime
from typing import Any

# One logger for the whole hub, as documented: "pyodio.hub".
_LOGGER = logging.getLogger(__package__)

# Change kinds passed to on_change listeners
ADDED = "added"
UPDATED = "updated"
REMOVED = "removed"
POSITION = "position"
TRACKLIST = "tracklist"
DISCOVERED = "discovered"
PROGRESS = "progress"

ChangeListener = Callable[[str, Any], None]


class _Notifier:
    """Tiny fan-out helper for per-domain change listeners."""

    __slots__ = ("_listeners",)

    def __init__(self) -> None:
        self._listeners: list[ChangeListener] = []

    def subscribe(self, listener: ChangeListener) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def notify(self, change: str, obj: Any) -> None:
        for listener in list(self._listeners):
            try:
                listener(change, obj)
            except Exception:
                _LOGGER.exception("Change listener failed for %s", change)


def _as_list(data: Any) -> list[dict[str, Any]]:
    """SSE payloads may be a single object or a batch; normalize to a list."""
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        return [data]
    return []


def _aware(moment: datetime | None) -> datetime | None:
    if moment is not None and moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment


class EntityMap[E](Mapping[str, E]):
    """Read-only mapping of live entities, keyed by their natural id."""

    def __init__(self) -> None:
        self._items: dict[str, E] = {}

    def __getitem__(self, key: str) -> E:
        return self._items[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)
