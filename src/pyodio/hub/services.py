"""systemd units."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from ..models import ServiceState
from ..sse import OdioEvent
from ._base import ADDED, REMOVED, UPDATED, ChangeListener, EntityMap, _as_list, _Notifier

if TYPE_CHECKING:
    from .core import OdioHub

EVENT_SERVICE_UPDATED = "service.updated"


class Service:
    """A live systemd unit with lifecycle commands."""

    def __init__(self, hub: OdioHub, state: ServiceState) -> None:
        self._hub = hub
        self.state = state

    def __repr__(self) -> str:
        return f"<Service {self.state.key} running={self.running}>"

    @property
    def name(self) -> str:
        return self.state.name

    @property
    def scope(self) -> str:
        return self.state.scope

    @property
    def running(self) -> bool:
        return self.state.running

    @property
    def enabled(self) -> bool:
        return self.state.enabled

    @property
    def description(self) -> str:
        return self.state.description

    async def start(self) -> None:
        await self._hub.client.service_start(self.scope, self.name)

    async def stop(self) -> None:
        await self._hub.client.service_stop(self.scope, self.name)

    async def restart(self) -> None:
        await self._hub.client.service_restart(self.scope, self.name)

    async def enable(self) -> None:
        await self._hub.client.service_enable(self.scope, self.name)

    async def disable(self) -> None:
        await self._hub.client.service_disable(self.scope, self.name)


class Services(EntityMap[Service]):
    """Live systemd services, keyed by ``scope/name``."""

    def __init__(self, hub: OdioHub) -> None:
        super().__init__()
        self._hub = hub
        self._notifier = _Notifier()

    def on_change(self, listener: ChangeListener) -> Callable[[], None]:
        return self._notifier.subscribe(listener)

    def find(self, name: str, scope: str | None = None) -> Service | None:
        """Look up a service by unit name (optionally restricted to a scope)."""
        for service in self._items.values():
            if service.name == name and (scope is None or service.scope == scope):
                return service
        return None

    def _set_snapshot(self, states: list[ServiceState]) -> None:
        seen = set()
        for state in states:
            seen.add(state.key)
            self._upsert(state)
        for key in list(self._items):
            if key not in seen:
                self._notifier.notify(REMOVED, self._items.pop(key))

    def _upsert(self, state: ServiceState) -> None:
        service = self._items.get(state.key)
        if service is None:
            service = Service(self._hub, state)
            self._items[state.key] = service
            self._notifier.notify(ADDED, service)
        else:
            service.state = state
            self._notifier.notify(UPDATED, service)

    def _handle_event(self, event: OdioEvent) -> None:
        if event.type == EVENT_SERVICE_UPDATED:
            for item in _as_list(event.data):
                self._upsert(ServiceState.from_dict(item))
