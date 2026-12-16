"""Server identity and enabled backends."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class Backends:
    """Which odio-api backends are enabled on the server."""

    bluetooth: bool = False
    input: bool = False
    mpris: bool = False
    power: bool = False
    pulseaudio: bool = False
    systemd: bool = False
    upgrade: bool = False
    zeroconf: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Backends:
        return cls(
            bluetooth=bool(data.get("bluetooth", False)),
            input=bool(data.get("input", False)),
            mpris=bool(data.get("mpris", False)),
            power=bool(data.get("power", False)),
            pulseaudio=bool(data.get("pulseaudio", False)),
            systemd=bool(data.get("systemd", False)),
            upgrade=bool(data.get("upgrade", False)),
            zeroconf=bool(data.get("zeroconf", False)),
        )


@dataclass(slots=True)
class ServerInfo:
    """Response of ``GET /server``."""

    hostname: str = ""
    os_platform: str = ""
    os_version: str = ""
    api_sw: str = ""
    api_version: str = ""
    backends: Backends = field(default_factory=Backends)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ServerInfo:
        return cls(
            hostname=data.get("hostname", ""),
            os_platform=data.get("os_platform", ""),
            os_version=data.get("os_version", ""),
            api_sw=data.get("api_sw", ""),
            api_version=data.get("api_version", ""),
            backends=Backends.from_dict(data.get("backends") or {}),
        )
