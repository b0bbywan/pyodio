"""Audio server, streams, outputs and processing features."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ProcessingStatus(StrEnum):
    """States of an audio processing feature."""

    DISABLED = "disabled"
    ACTIVE = "active"
    ERROR = "error"


@dataclass(slots=True)
class AudioServerState:
    """Response of ``GET /audio/server`` — the master volume/mute state."""

    kind: str = ""
    default_sink: str = ""
    volume: float = 0.0
    muted: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AudioServerState:
        return cls(
            kind=data.get("kind", ""),
            default_sink=data.get("default_sink", ""),
            volume=float(data.get("volume", 0.0)),
            muted=bool(data.get("muted", False)),
        )


@dataclass(slots=True)
class AudioClientState:
    """A per-application audio stream (PulseAudio/PipeWire sink input)."""

    id: int = 0
    name: str = ""
    app: str = ""
    muted: bool = False
    volume: float = 0.0
    corked: bool = False
    backend: str = ""
    binary: str = ""
    user: str = ""
    host: str = ""
    props: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AudioClientState:
        return cls(
            id=int(data.get("id", 0)),
            name=data.get("name", ""),
            app=data.get("app", ""),
            muted=bool(data.get("muted", False)),
            volume=float(data.get("volume", 0.0)),
            corked=bool(data.get("corked", False)),
            backend=data.get("backend", ""),
            binary=data.get("binary", ""),
            user=data.get("user", ""),
            host=data.get("host", ""),
            props=dict(data.get("props") or {}),
        )


@dataclass(slots=True)
class AudioOutputState:
    """An audio output device (PulseAudio/PipeWire sink)."""

    id: int = 0
    name: str = ""
    description: str = ""
    nick: str = ""
    muted: bool = False
    volume: float = 0.0
    state: str = ""
    default: bool = False
    driver: str = ""
    active_port: str = ""
    is_network: bool = False
    props: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AudioOutputState:
        return cls(
            id=int(data.get("id", 0)),
            name=data.get("name", ""),
            description=data.get("description", ""),
            nick=data.get("nick", ""),
            muted=bool(data.get("muted", False)),
            volume=float(data.get("volume", 0.0)),
            state=data.get("state", ""),
            default=bool(data.get("default", False)),
            driver=data.get("driver", ""),
            active_port=data.get("active_port", ""),
            is_network=bool(data.get("is_network", False)),
            props=dict(data.get("props") or {}),
        )


@dataclass(slots=True)
class ProcessingFeatureState:
    """An audio processing feature (odio-api 0.19+).

    ``name`` is ``mono``, ``network_sink`` or ``zeroconf_discover``; ``error``
    explains an ``error`` status.
    """

    name: str = ""
    status: str = ProcessingStatus.DISABLED
    error: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProcessingFeatureState:
        return cls(
            name=data.get("name", ""),
            status=data.get("state", ProcessingStatus.DISABLED),
            error=data.get("error", ""),
        )


@dataclass(slots=True)
class AudioSnapshot:
    """Response of ``GET /audio`` — the unified audio state.

    ``processing`` is only sent when the server has audio processing
    configured (odio-api 0.19+); it stays empty otherwise.
    """

    kind: str = ""
    clients: list[AudioClientState] = field(default_factory=list)
    outputs: list[AudioOutputState] = field(default_factory=list)
    processing: list[ProcessingFeatureState] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AudioSnapshot:
        return cls(
            kind=data.get("kind", ""),
            clients=[AudioClientState.from_dict(c) for c in data.get("clients") or []],
            outputs=[AudioOutputState.from_dict(o) for o in data.get("outputs") or []],
            processing=[ProcessingFeatureState.from_dict(f) for f in data.get("processing") or []],
        )
