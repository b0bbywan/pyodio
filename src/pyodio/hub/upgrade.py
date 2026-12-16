"""Upgrade status, run progress and actions."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from ..models import UpgradeRunState, UpgradeRunStateValue, UpgradeStatus
from ..sse import OdioEvent
from ._base import PROGRESS, UPDATED, ChangeListener, _as_list, _Notifier

if TYPE_CHECKING:
    from .core import OdioHub

EVENT_UPGRADE_INFO = "upgrade.info"
EVENT_UPGRADE_PROGRESS = "upgrade.progress"


class Upgrade:
    """Live upgrade status: available version, run progress, actions."""

    def __init__(self, hub: OdioHub) -> None:
        self._hub = hub
        self._notifier = _Notifier()
        self.status: UpgradeStatus | None = None

    def on_change(self, listener: ChangeListener) -> Callable[[], None]:
        return self._notifier.subscribe(listener)

    @property
    def available(self) -> bool:
        return bool(self.status and self.status.upgrade_available)

    @property
    def current_version(self) -> str:
        return self.status.current if self.status else ""

    @property
    def latest_version(self) -> str:
        return self.status.latest if self.status else ""

    @property
    def in_progress(self) -> bool:
        return bool(self.status and self.status.run.running)

    @property
    def progress_percent(self) -> int | None:
        return self.status.run.percent if self.status else None

    async def check(self) -> None:
        """Trigger an upgrade availability check."""
        await self._hub.client.upgrade_check()

    async def start(self) -> None:
        """Start the upgrade. Raises :class:`OdioApiError` (409) if already running."""
        await self._hub.client.upgrade_start()

    def _set_status(self, status: UpgradeStatus | None) -> None:
        self.status = status
        if status is not None:
            self._notifier.notify(UPDATED, self)

    def _clear(self) -> None:
        """Forget the status: the backend is disabled on the server."""
        if self.status is not None:
            self.status = None
            self._notifier.notify(UPDATED, self)

    def _handle_event(self, event: OdioEvent) -> None:
        if event.type == EVENT_UPGRADE_INFO:
            for item in _as_list(event.data):
                self._apply_info(item)
        elif event.type == EVENT_UPGRADE_PROGRESS:
            for item in _as_list(event.data):
                self._apply_progress(item)

    def _apply_info(self, data: dict[str, Any]) -> None:
        if self.status is None:
            self.status = UpgradeStatus()
        if "state" in data:
            self._apply_lifecycle(self.status, data)
        else:
            # Detector-status shape; keep run/capability fields the event lacks.
            fresh = UpgradeStatus.from_dict(data)
            fresh.run = UpgradeRunState.from_dict(data["run"]) if "run" in data else self.status.run
            if "can_check" not in data:
                fresh.can_check = self.status.can_check
            if "can_upgrade" not in data:
                fresh.can_upgrade = self.status.can_upgrade
            self.status = fresh
        self._notifier.notify(UPDATED, self)

    @staticmethod
    def _apply_lifecycle(status: UpgradeStatus, data: dict[str, Any]) -> None:
        """Run-lifecycle shape — a ``RunState`` snapshot, authoritative for completion.

        The server emits it for both systemd-triggered runs (unit result) and
        scripts run directly (socket ``end``); the terminal ``state`` is the
        verdict: ``idle`` means the run succeeded, ``failed`` that it failed.
        """
        run = UpgradeRunState.from_dict(data)
        prev = status.run
        if run.running:
            # Keep script-reported progress the lifecycle event lacks.
            run.percent = run.percent if run.percent is not None else prev.percent
            run.step = run.step if run.step is not None else prev.step
        else:
            run.percent = None
            run.step = None
            if prev.running and run.state == UpgradeRunStateValue.IDLE:
                # Installed latest; reflect it without waiting for re-detection.
                status.upgrade_available = False
                if status.latest:
                    status.current = status.latest
        status.run = run

    def _apply_progress(self, data: dict[str, Any]) -> None:
        if self.status is None:
            self.status = UpgradeStatus()
        run = self.status.run
        kind = data.get("event")
        if kind == "begin":
            run.state = UpgradeRunStateValue.RUNNING
            run.percent = 0
            if isinstance(data.get("step"), str):
                run.step = data["step"]
        elif kind == "progress":
            run.state = UpgradeRunStateValue.RUNNING
            if isinstance(data.get("percent"), int):
                run.percent = data["percent"]
            if isinstance(data.get("step"), str):
                run.step = data["step"]
        # Raw script line; the run is closed by the lifecycle upgrade.info
        # the server derives from it (or from the systemd unit result).
        elif kind == "end" and data.get("success"):
            run.percent = 100
        self._notifier.notify(PROGRESS, self)
