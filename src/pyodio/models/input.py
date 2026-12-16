"""Remote-control devices, bindings and key events."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class InputDeviceKind(StrEnum):
    """How odio-api recognised an input device."""

    IR = "ir"
    CEC = "cec"
    GPIO = "gpio"
    FORCED = "forced"


class InputDeviceStatus(StrEnum):
    """Lifecycle of a handled input device."""

    OPENING = "opening"
    ACTIVE = "active"
    DENIED = "denied"


class KeyState(StrEnum):
    """Key transitions published by ``input.key``."""

    PRESSED = "pressed"
    RELEASED = "released"


@dataclass(slots=True)
class InputDeviceState:
    """A remote-control input device handled by odio-api (0.18+).

    The JSON ``state`` key is exposed as ``status``.
    """

    path: str = ""
    name: str = ""
    kind: str = ""
    status: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InputDeviceState:
        return cls(
            path=data.get("path", ""),
            name=data.get("name", ""),
            kind=data.get("kind", ""),
            status=data.get("state", ""),
        )


@dataclass(slots=True)
class InputBinding:
    """A key bound to an action, ``unit`` set for service actions."""

    key: str = ""
    action: str = ""
    unit: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InputBinding:
        return cls(key=data.get("key", ""), action=data.get("action", ""), unit=data.get("unit", ""))


@dataclass(slots=True)
class InputStatus:
    """Response of ``GET /input``: handled devices and effective bindings."""

    devices: list[InputDeviceState] = field(default_factory=list)
    bindings: list[InputBinding] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InputStatus:
        return cls(
            devices=[InputDeviceState.from_dict(d) for d in data.get("devices") or []],
            bindings=[InputBinding.from_dict(b) for b in data.get("bindings") or []],
        )


@dataclass(slots=True)
class InputKeyEvent:
    """Payload of ``input.key``: a bound key pressed or released on a device."""

    device: str = ""
    key: str = ""
    code: int = 0
    state: str = KeyState.PRESSED
    action: str = ""

    @property
    def pressed(self) -> bool:
        return self.state == KeyState.PRESSED

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InputKeyEvent:
        return cls(
            device=data.get("device", ""),
            key=data.get("key", ""),
            code=int(data.get("code", 0)),
            state=data.get("state", KeyState.PRESSED),
            action=data.get("action", ""),
        )
