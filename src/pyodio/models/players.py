"""MPRIS players, capabilities and tracklists."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from ._base import _parse_datetime

MPRIS_BUS_PREFIX = "org.mpris.MediaPlayer2."


class PlaybackStatus(StrEnum):
    """MPRIS playback status values."""

    PLAYING = "Playing"
    PAUSED = "Paused"
    STOPPED = "Stopped"


class LoopStatus(StrEnum):
    """MPRIS loop status values."""

    NONE = "None"
    TRACK = "Track"
    PLAYLIST = "Playlist"


def _length_micros(metadata: dict[str, str]) -> int | None:
    """Track length in microseconds from flattened ``mpris:length`` metadata."""
    raw = metadata.get("mpris:length")
    if raw is None:
        return None
    try:
        return int(float(raw))
    except ValueError:
        return None


@dataclass(slots=True)
class PlayerCapabilities:
    """MPRIS capabilities of a player."""

    can_play: bool = False
    can_pause: bool = False
    can_go_next: bool = False
    can_go_previous: bool = False
    can_seek: bool = False
    can_control: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlayerCapabilities:
        return cls(
            can_play=bool(data.get("can_play", False)),
            can_pause=bool(data.get("can_pause", False)),
            can_go_next=bool(data.get("can_go_next", False)),
            can_go_previous=bool(data.get("can_go_previous", False)),
            can_seek=bool(data.get("can_seek", False)),
            can_control=bool(data.get("can_control", False)),
        )


@dataclass(slots=True)
class PlayerState:
    """State snapshot of an MPRIS player.

    Positions and durations are in microseconds, matching MPRIS.
    ``metadata`` values are always strings (the server flattens them).
    """

    bus_name: str
    identity: str = ""
    playback_status: str = PlaybackStatus.STOPPED
    loop_status: str | None = None
    shuffle: bool | None = None
    volume: float | None = None
    position: int | None = None
    position_updated_at: datetime | None = None
    rate: float | None = None
    metadata: dict[str, str] = field(default_factory=dict)
    capabilities: PlayerCapabilities = field(default_factory=PlayerCapabilities)
    tracklist_supported: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlayerState:
        return cls(
            bus_name=data.get("bus_name", ""),
            identity=data.get("identity", ""),
            playback_status=data.get("playback_status", PlaybackStatus.STOPPED),
            loop_status=data.get("loop_status"),
            shuffle=data.get("shuffle"),
            volume=data.get("volume"),
            position=data.get("position"),
            position_updated_at=_parse_datetime(data.get("position_updated_at")),
            rate=data.get("rate"),
            metadata=dict(data.get("metadata") or {}),
            capabilities=PlayerCapabilities.from_dict(data.get("capabilities") or {}),
            tracklist_supported=bool(data.get("tracklist_supported", False)),
        )

    @property
    def app_name(self) -> str:
        """Short application name derived from the MPRIS bus name."""
        if self.bus_name.startswith(MPRIS_BUS_PREFIX):
            return self.bus_name[len(MPRIS_BUS_PREFIX) :]
        return self.bus_name

    @property
    def is_playing(self) -> bool:
        return self.playback_status == PlaybackStatus.PLAYING

    @property
    def title(self) -> str | None:
        return self.metadata.get("xesam:title")

    @property
    def artist(self) -> str | None:
        return self.metadata.get("xesam:artist")

    @property
    def album(self) -> str | None:
        return self.metadata.get("xesam:album")

    @property
    def art_url(self) -> str | None:
        return self.metadata.get("mpris:artUrl")

    @property
    def track_id(self) -> str | None:
        return self.metadata.get("mpris:trackid")

    @property
    def duration(self) -> int | None:
        """Track length in microseconds, from ``mpris:length`` metadata."""
        return _length_micros(self.metadata)


@dataclass(slots=True)
class Track:
    """An entry in a player's tracklist.

    ``track_id`` is the MPRIS track object path (unique within a tracklist).
    ``metadata`` values are always strings (the server flattens them).
    """

    track_id: str
    metadata: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Track:
        return cls(
            track_id=data.get("track_id", ""),
            metadata=dict(data.get("metadata") or {}),
        )

    @property
    def title(self) -> str | None:
        return self.metadata.get("xesam:title")

    @property
    def artist(self) -> str | None:
        return self.metadata.get("xesam:artist")

    @property
    def album(self) -> str | None:
        return self.metadata.get("xesam:album")

    @property
    def art_url(self) -> str | None:
        return self.metadata.get("mpris:artUrl")

    @property
    def duration(self) -> int | None:
        """Track length in microseconds, from ``mpris:length`` metadata."""
        return _length_micros(self.metadata)


@dataclass(slots=True)
class TracklistState:
    """A player's tracklist: response of ``GET /players/{player}/tracklist``
    and payload of the ``player.tracklist.updated`` event."""

    can_edit_tracks: bool = False
    tracks: list[Track] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TracklistState:
        return cls(
            can_edit_tracks=bool(data.get("can_edit_tracks", False)),
            tracks=[Track.from_dict(t) for t in data.get("tracks") or [] if isinstance(t, dict)],
        )
