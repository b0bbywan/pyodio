"""Power capabilities and pending reboot."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class PowerCapabilities:
    """Response of ``GET /power`` and payload of ``power.updated``.

    ``reboot_required`` / ``reboot_required_by`` come from odio-api 0.18.2+
    (the system's reboot-required flag and the packages that raised it);
    older servers leave them at their defaults.
    """

    reboot: bool = False
    power_off: bool = False
    reboot_required: bool = False
    reboot_required_by: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PowerCapabilities:
        return cls(
            reboot=bool(data.get("reboot", False)),
            power_off=bool(data.get("power_off", False)),
            reboot_required=bool(data.get("reboot_required", False)),
            reboot_required_by=[str(pkg) for pkg in data.get("reboot_required_by") or []],
        )
