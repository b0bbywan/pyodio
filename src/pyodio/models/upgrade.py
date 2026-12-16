"""Upgrade status and runs."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from ._base import _parse_datetime


class UpgradeRunStateValue(StrEnum):
    """States of an upgrade run."""

    IDLE = "idle"
    RUNNING = "running"
    FAILED = "failed"


@dataclass(slots=True)
class UpgradeRunState:
    """Live state of an upgrade run."""

    state: str = UpgradeRunStateValue.IDLE
    origin: str = ""
    percent: int | None = None
    step: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UpgradeRunState:
        return cls(
            state=data.get("state", UpgradeRunStateValue.IDLE),
            origin=data.get("origin", ""),
            percent=data.get("percent"),
            step=data.get("step"),
            started_at=_parse_datetime(data.get("started_at")),
            finished_at=_parse_datetime(data.get("finished_at")),
        )

    @property
    def running(self) -> bool:
        return self.state == UpgradeRunStateValue.RUNNING


@dataclass(slots=True)
class UpgradeStatus:
    """Response of ``GET /upgrade``."""

    current: str = ""
    latest: str = ""
    upgrade_available: bool = False
    checked_at: datetime | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    run: UpgradeRunState = field(default_factory=UpgradeRunState)
    can_check: bool = False
    can_upgrade: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UpgradeStatus:
        return cls(
            current=data.get("current", ""),
            latest=data.get("latest", ""),
            upgrade_available=bool(data.get("upgrade_available", False)),
            checked_at=_parse_datetime(data.get("checked_at")),
            extra=dict(data.get("extra") or {}),
            run=UpgradeRunState.from_dict(data.get("run") or {}),
            can_check=bool(data.get("can_check", False)),
            can_upgrade=bool(data.get("can_upgrade", False)),
        )
