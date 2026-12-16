"""High-level, stateful odio client.

:class:`OdioHub` connects once, snapshots the server state, then keeps it
live through the SSE event stream (with automatic reconnection and
resynchronization). State is exposed as entity objects — :class:`Player`,
:class:`AudioClient`, :class:`AudioOutput`, :class:`ProcessingFeature`,
:class:`Service`, :class:`BluetoothDevice`, :class:`InputDevice` — that
carry both the latest state and the commands that act on it::

    async with pyodio.connect("http://odio.local:8018") as odio:
        player = odio.players.find("spotify")
        await player.play_pause()
        await odio.audio.set_volume(0.4)
        odio.players.on_change(lambda change, p: print(change, p.title))
"""

from __future__ import annotations

from ._base import ADDED, DISCOVERED, POSITION, PROGRESS, REMOVED, TRACKLIST, UPDATED, ChangeListener, EntityMap
from .audio import (
    EVENT_AUDIO_OUTPUT_REMOVED,
    EVENT_AUDIO_OUTPUT_UPDATED,
    EVENT_AUDIO_PROCESSING,
    EVENT_AUDIO_REMOVED,
    EVENT_AUDIO_UPDATED,
    Audio,
    AudioClient,
    AudioOutput,
    ProcessingFeature,
)
from .bluetooth import EVENT_BLUETOOTH_DISCOVERED, EVENT_BLUETOOTH_UPDATED, Bluetooth, BluetoothDevice
from .core import OdioHub, connect
from .input import EVENT_INPUT_KEY, EVENT_INPUT_UPDATED, Input, InputDevice
from .players import (
    EVENT_PLAYER_ADDED,
    EVENT_PLAYER_POSITION,
    EVENT_PLAYER_REMOVED,
    EVENT_PLAYER_TRACKLIST,
    EVENT_PLAYER_UPDATED,
    Player,
    Players,
)
from .power import EVENT_POWER_ACTION, EVENT_POWER_UPDATED, Power
from .services import EVENT_SERVICE_UPDATED, Service, Services
from .upgrade import EVENT_UPGRADE_INFO, EVENT_UPGRADE_PROGRESS, Upgrade

__all__ = [
    "ADDED",
    "DISCOVERED",
    "EVENT_AUDIO_OUTPUT_REMOVED",
    "EVENT_AUDIO_OUTPUT_UPDATED",
    "EVENT_AUDIO_PROCESSING",
    "EVENT_AUDIO_REMOVED",
    "EVENT_AUDIO_UPDATED",
    "EVENT_BLUETOOTH_DISCOVERED",
    "EVENT_BLUETOOTH_UPDATED",
    "EVENT_INPUT_KEY",
    "EVENT_INPUT_UPDATED",
    "EVENT_PLAYER_ADDED",
    "EVENT_PLAYER_POSITION",
    "EVENT_PLAYER_REMOVED",
    "EVENT_PLAYER_TRACKLIST",
    "EVENT_PLAYER_UPDATED",
    "EVENT_POWER_ACTION",
    "EVENT_POWER_UPDATED",
    "EVENT_SERVICE_UPDATED",
    "EVENT_UPGRADE_INFO",
    "EVENT_UPGRADE_PROGRESS",
    "POSITION",
    "PROGRESS",
    "REMOVED",
    "TRACKLIST",
    "UPDATED",
    "Audio",
    "AudioClient",
    "AudioOutput",
    "Bluetooth",
    "BluetoothDevice",
    "ChangeListener",
    "EntityMap",
    "Input",
    "InputDevice",
    "OdioHub",
    "Player",
    "Players",
    "Power",
    "ProcessingFeature",
    "Service",
    "Services",
    "Upgrade",
    "connect",
]
