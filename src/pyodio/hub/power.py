"""Power capabilities, pending reboot and actions."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from ..models import PowerCapabilities
from ..sse import OdioEvent
from ._base import UPDATED, ChangeListener, _as_list, _Notifier

if TYPE_CHECKING:
    from .core import OdioHub

EVENT_POWER_ACTION = "power.action"
EVENT_POWER_UPDATED = "power.updated"


class Power:
    """Power capabilities, pending-reboot flag and actions."""

    def __init__(self, hub: OdioHub) -> None:
        self._hub = hub
        self._notifier = _Notifier()
        self.capabilities: PowerCapabilities | None = None

    def on_change(self, listener: ChangeListener) -> Callable[[], None]:
        return self._notifier.subscribe(listener)

    @property
    def can_reboot(self) -> bool:
        return bool(self.capabilities and self.capabilities.reboot)

    @property
    def can_power_off(self) -> bool:
        return bool(self.capabilities and self.capabilities.power_off)

    @property
    def reboot_required(self) -> bool:
        """Whether the system asks for a reboot (e.g. after an upgrade)."""
        return bool(self.capabilities and self.capabilities.reboot_required)

    @property
    def reboot_required_by(self) -> list[str]:
        """Packages that asked for the pending reboot, in hook order."""
        return list(self.capabilities.reboot_required_by) if self.capabilities else []

    async def reboot(self) -> None:
        await self._hub.client.reboot()

    async def power_off(self) -> None:
        await self._hub.client.power_off()

    def _set_capabilities(self, capabilities: PowerCapabilities | None) -> None:
        self.capabilities = capabilities
        if capabilities is not None:
            self._notifier.notify(UPDATED, self)

    def _clear(self) -> None:
        """Forget the capabilities: the backend is disabled on the server."""
        if self.capabilities is not None:
            self.capabilities = None
            self._notifier.notify(UPDATED, self)

    def _handle_event(self, event: OdioEvent) -> None:
        if event.type == EVENT_POWER_UPDATED:
            for item in _as_list(event.data):
                self._set_capabilities(PowerCapabilities.from_dict(item))
