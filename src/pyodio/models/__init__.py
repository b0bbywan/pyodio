"""Typed models mirroring the odio-api JSON payloads.

Every model parses tolerantly with :meth:`from_dict`: unknown keys are
ignored and missing keys fall back to defaults, so newer or older servers
never break parsing.
"""

from __future__ import annotations

from .audio import (
    AudioClientState,
    AudioOutputState,
    AudioServerState,
    AudioSnapshot,
    ProcessingFeatureState,
    ProcessingStatus,
)
from .bluetooth import BluetoothDeviceState, BluetoothState
from .input import (
    InputBinding,
    InputDeviceKind,
    InputDeviceState,
    InputDeviceStatus,
    InputKeyEvent,
    InputStatus,
    KeyState,
)
from .players import (
    MPRIS_BUS_PREFIX,
    LoopStatus,
    PlaybackStatus,
    PlayerCapabilities,
    PlayerState,
    Track,
    TracklistState,
)
from .power import PowerCapabilities
from .server import Backends, ServerInfo
from .services import ServiceScope, ServiceState
from .upgrade import UpgradeRunState, UpgradeRunStateValue, UpgradeStatus

__all__ = [
    "MPRIS_BUS_PREFIX",
    "AudioClientState",
    "AudioOutputState",
    "AudioServerState",
    "AudioSnapshot",
    "Backends",
    "BluetoothDeviceState",
    "BluetoothState",
    "InputBinding",
    "InputDeviceKind",
    "InputDeviceState",
    "InputDeviceStatus",
    "InputKeyEvent",
    "InputStatus",
    "KeyState",
    "LoopStatus",
    "PlaybackStatus",
    "PlayerCapabilities",
    "PlayerState",
    "PowerCapabilities",
    "ProcessingFeatureState",
    "ProcessingStatus",
    "ServerInfo",
    "ServiceScope",
    "ServiceState",
    "Track",
    "TracklistState",
    "UpgradeRunState",
    "UpgradeRunStateValue",
    "UpgradeStatus",
]
