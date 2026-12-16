"""Bluetooth adapter and devices."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ._base import _parse_datetime


@dataclass(slots=True)
class BluetoothDeviceState:
    """A Bluetooth device known to or discovered by the adapter."""

    address: str = ""
    name: str = ""
    paired: bool = False
    bonded: bool = False
    trusted: bool = False
    connected: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BluetoothDeviceState:
        return cls(
            address=data.get("address", ""),
            name=data.get("name", ""),
            paired=bool(data.get("paired", False)),
            bonded=bool(data.get("bonded", False)),
            trusted=bool(data.get("trusted", False)),
            connected=bool(data.get("connected", False)),
        )


@dataclass(slots=True)
class BluetoothState:
    """Response of ``GET /bluetooth`` — adapter state plus known devices."""

    powered: bool = False
    discoverable: bool = False
    pairable: bool = False
    pairing_active: bool = False
    pairing_until: datetime | None = None
    scanning: bool = False
    known_devices: list[BluetoothDeviceState] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BluetoothState:
        return cls(
            powered=bool(data.get("powered", False)),
            discoverable=bool(data.get("discoverable", False)),
            pairable=bool(data.get("pairable", False)),
            pairing_active=bool(data.get("pairing_active", False)),
            pairing_until=_parse_datetime(data.get("pairing_until")),
            scanning=bool(data.get("scanning", False)),
            known_devices=[BluetoothDeviceState.from_dict(d) for d in data.get("known_devices") or []],
        )
