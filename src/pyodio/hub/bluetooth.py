"""Bluetooth adapter and devices."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from ..models import BluetoothDeviceState, BluetoothState
from ..sse import OdioEvent
from ._base import DISCOVERED, REMOVED, UPDATED, ChangeListener, EntityMap, _as_list, _Notifier

if TYPE_CHECKING:
    from .core import OdioHub

EVENT_BLUETOOTH_UPDATED = "bluetooth.updated"
EVENT_BLUETOOTH_DISCOVERED = "bluetooth.discovered"


class BluetoothDevice:
    """A live Bluetooth device."""

    def __init__(self, hub: OdioHub, state: BluetoothDeviceState) -> None:
        self._hub = hub
        self.state = state

    def __repr__(self) -> str:
        return f"<BluetoothDevice {self.address} {self.name!r} connected={self.connected}>"

    @property
    def address(self) -> str:
        return self.state.address

    @property
    def name(self) -> str:
        return self.state.name

    @property
    def paired(self) -> bool:
        return self.state.paired

    @property
    def connected(self) -> bool:
        return self.state.connected

    async def connect(self) -> None:
        await self._hub.client.bluetooth_connect(self.address)

    async def disconnect(self) -> None:
        await self._hub.client.bluetooth_disconnect(self.address)


class Bluetooth:
    """Live Bluetooth adapter state and devices, keyed by MAC address."""

    def __init__(self, hub: OdioHub) -> None:
        self._hub = hub
        self._notifier = _Notifier()
        self.state: BluetoothState | None = None
        self.devices: EntityMap[BluetoothDevice] = EntityMap()

    def on_change(self, listener: ChangeListener) -> Callable[[], None]:
        return self._notifier.subscribe(listener)

    @property
    def powered(self) -> bool:
        return self.state.powered if self.state else False

    @property
    def scanning(self) -> bool:
        return self.state.scanning if self.state else False

    @property
    def pairing_active(self) -> bool:
        return self.state.pairing_active if self.state else False

    @property
    def connected_devices(self) -> list[BluetoothDevice]:
        return [d for d in self.devices.values() if d.connected]

    async def power_up(self) -> None:
        await self._hub.client.bluetooth_power_up()

    async def power_down(self) -> None:
        await self._hub.client.bluetooth_power_down()

    async def pairing_mode(self) -> None:
        await self._hub.client.bluetooth_pairing_mode()

    async def scan(self) -> None:
        await self._hub.client.bluetooth_scan()

    async def scan_stop(self) -> None:
        await self._hub.client.bluetooth_scan_stop()

    async def connect(self, address: str) -> None:
        await self._hub.client.bluetooth_connect(address)

    async def disconnect(self, address: str) -> None:
        await self._hub.client.bluetooth_disconnect(address)

    def _set_state(self, state: BluetoothState) -> None:
        self.state = state
        for device_state in state.known_devices:
            self._upsert(device_state, DISCOVERED)
        self._notifier.notify(UPDATED, self)

    def _clear(self) -> None:
        """Drop the adapter and its devices: the backend is disabled on the server."""
        for address in list(self.devices._items):
            self._notifier.notify(REMOVED, self.devices._items.pop(address))
        if self.state is not None:
            self.state = None
            self._notifier.notify(UPDATED, self)

    def _upsert(self, state: BluetoothDeviceState, change: str) -> None:
        device = self.devices._items.get(state.address)
        if device is None:
            self.devices._items[state.address] = device = BluetoothDevice(self._hub, state)
            self._notifier.notify(change, device)
        else:
            device.state = state
            self._notifier.notify(UPDATED, device)

    def _handle_event(self, event: OdioEvent) -> None:
        if event.type == EVENT_BLUETOOTH_UPDATED:
            for item in _as_list(event.data):
                self._set_state(BluetoothState.from_dict(item))
        elif event.type == EVENT_BLUETOOTH_DISCOVERED:
            for item in _as_list(event.data):
                self._upsert(BluetoothDeviceState.from_dict(item), DISCOVERED)
