"""systemd units."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class ServiceScope(StrEnum):
    """systemd unit scopes exposed by odio-api."""

    SYSTEM = "system"
    USER = "user"


@dataclass(slots=True)
class ServiceState:
    """A systemd unit exposed by odio-api."""

    name: str = ""
    scope: str = ServiceScope.USER
    active_state: str = ""
    running: bool = False
    enabled: bool = False
    exists: bool = False
    description: str = ""
    url: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ServiceState:
        return cls(
            name=data.get("name", ""),
            scope=data.get("scope", ServiceScope.USER),
            active_state=data.get("active_state", ""),
            running=bool(data.get("running", False)),
            enabled=bool(data.get("enabled", False)),
            exists=bool(data.get("exists", False)),
            description=data.get("description", ""),
            url=data.get("url", ""),
        )

    @property
    def key(self) -> str:
        """Unique key for a service: ``scope/name``."""
        return f"{self.scope}/{self.name}"
