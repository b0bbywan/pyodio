"""MPRIS players and their tracklists."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from ..exceptions import OdioApiError
from ..models import PlaybackStatus, PlayerCapabilities, PlayerState, Track, TracklistState
from ..sse import OdioEvent
from ._base import (
    _LOGGER,
    ADDED,
    POSITION,
    REMOVED,
    TRACKLIST,
    UPDATED,
    ChangeListener,
    EntityMap,
    _as_list,
    _aware,
    _Notifier,
)

if TYPE_CHECKING:
    from .core import OdioHub

EVENT_PLAYER_UPDATED = "player.updated"
EVENT_PLAYER_ADDED = "player.added"
EVENT_PLAYER_REMOVED = "player.removed"
EVENT_PLAYER_POSITION = "player.position"
EVENT_PLAYER_TRACKLIST = "player.tracklist.updated"


def _track_ref(track: Track | str) -> str:
    return track.track_id if isinstance(track, Track) else track


class Player:
    """A live MPRIS player: current state plus transport commands."""

    def __init__(self, hub: OdioHub, state: PlayerState) -> None:
        self._hub = hub
        self.state = state
        self.available = True
        #: Live tracklist, or ``None`` until fetched (kept fresh via SSE).
        self.tracklist: TracklistState | None = None

    def __repr__(self) -> str:
        return f"<Player {self.bus_name} {self.state.playback_status}>"

    # State shortcuts -----------------------------------------------------
    @property
    def bus_name(self) -> str:
        return self.state.bus_name

    @property
    def app_name(self) -> str:
        return self.state.app_name

    @property
    def identity(self) -> str:
        return self.state.identity

    @property
    def playback_status(self) -> str:
        return self.state.playback_status

    @property
    def is_playing(self) -> bool:
        return self.available and self.state.is_playing

    @property
    def title(self) -> str | None:
        return self.state.title

    @property
    def artist(self) -> str | None:
        return self.state.artist

    @property
    def album(self) -> str | None:
        return self.state.album

    @property
    def art_url(self) -> str | None:
        return self.state.art_url

    @property
    def duration(self) -> int | None:
        """Track length in microseconds."""
        return self.state.duration

    @property
    def volume(self) -> float | None:
        return self.state.volume

    @property
    def shuffle(self) -> bool | None:
        return self.state.shuffle

    @property
    def loop_status(self) -> str | None:
        return self.state.loop_status

    @property
    def capabilities(self) -> PlayerCapabilities:
        return self.state.capabilities

    @property
    def metadata(self) -> dict[str, str]:
        return self.state.metadata

    @property
    def tracklist_supported(self) -> bool:
        """Whether the player implements the MPRIS TrackList interface."""
        return self.state.tracklist_supported

    @property
    def can_edit_tracks(self) -> bool:
        return bool(self.tracklist and self.tracklist.can_edit_tracks)

    @property
    def tracks(self) -> list[Track]:
        return self.tracklist.tracks if self.tracklist else []

    @property
    def current_track(self) -> Track | None:
        """The tracklist entry matching the current ``mpris:trackid``, if any."""
        current = self.state.track_id
        if current is None or self.tracklist is None:
            return None
        for track in self.tracklist.tracks:
            if track.track_id == current:
                return track
        return None

    @property
    def cover_url(self) -> str:
        """URL of the server-side cover art proxy for this player."""
        return self._hub.client.player_cover_url(
            self.bus_name, art_url=self.state.art_url, track_id=self.state.track_id
        )

    @property
    def position(self) -> int | None:
        """Current position in microseconds, extrapolated while playing.

        The server pushes position beacons periodically; between beacons the
        position is projected from the last known value and the playback rate.
        """
        state = self.state
        if state.position is None:
            return None
        updated_at = _aware(state.position_updated_at)
        if not self.is_playing or updated_at is None:
            return state.position
        elapsed = (datetime.now(UTC) - updated_at).total_seconds()
        rate = state.rate if state.rate else 1.0
        position = state.position + int(elapsed * rate * 1_000_000)
        duration = state.duration
        if duration is not None:
            position = min(position, duration)
        return max(position, 0)

    # Commands ------------------------------------------------------------
    async def play(self) -> None:
        await self._hub.client.player_play(self.bus_name)

    async def pause(self) -> None:
        await self._hub.client.player_pause(self.bus_name)

    async def play_pause(self) -> None:
        await self._hub.client.player_play_pause(self.bus_name)

    async def stop(self) -> None:
        await self._hub.client.player_stop(self.bus_name)

    async def next(self) -> None:
        await self._hub.client.player_next(self.bus_name)

    async def previous(self) -> None:
        await self._hub.client.player_previous(self.bus_name)

    async def seek(self, offset: int) -> None:
        """Seek relative to the current position, in microseconds."""
        await self._hub.client.player_seek(self.bus_name, offset)

    async def set_position(self, position: int, track_id: str | None = None) -> None:
        """Jump to an absolute position in microseconds.

        ``track_id`` defaults to the current track's id so the command is
        ignored server-side if the track changed in the meantime.
        """
        if track_id is None:
            track_id = self.state.track_id
        await self._hub.client.player_set_position(self.bus_name, position, track_id)

    async def set_volume(self, volume: float) -> None:
        await self._hub.client.player_set_volume(self.bus_name, volume)

    async def set_loop(self, loop: str) -> None:
        await self._hub.client.player_set_loop(self.bus_name, loop)

    async def set_shuffle(self, shuffle: bool) -> None:
        await self._hub.client.player_set_shuffle(self.bus_name, shuffle)

    # Tracklist -------------------------------------------------------------
    async def refresh_tracklist(self) -> TracklistState:
        """Fetch the tracklist from the server and cache it on the player."""
        self.tracklist = await self._hub.client.get_player_tracklist(self.bus_name)
        return self.tracklist

    async def go_to(self, track: Track | str) -> None:
        """Skip to a tracklist entry (a :class:`Track` or its id)."""
        await self._hub.client.player_tracklist_goto(self.bus_name, _track_ref(track))

    async def add_track(
        self, uri: str, *, after_track: Track | str | None = None, set_as_current: bool = False
    ) -> None:
        """Add ``uri`` to the tracklist, after ``after_track`` (default: append at the end)."""
        after = _track_ref(after_track) if after_track is not None else None
        await self._hub.client.player_tracklist_add(
            self.bus_name, uri, after_track=after, set_as_current=set_as_current
        )

    async def remove_track(self, track: Track | str) -> None:
        """Remove a tracklist entry (a :class:`Track` or its id)."""
        await self._hub.client.player_tracklist_remove(self.bus_name, _track_ref(track))


class Players(EntityMap[Player]):
    """Live MPRIS players, keyed by bus name."""

    def __init__(self, hub: OdioHub) -> None:
        super().__init__()
        self._hub = hub
        self._notifier = _Notifier()

    def on_change(self, listener: ChangeListener) -> Callable[[], None]:
        """Subscribe to player changes: listener(change, player)."""
        return self._notifier.subscribe(listener)

    def find(self, name: str) -> Player | None:
        """Look up a player by bus name, app name or identity (case-insensitive)."""
        if name in self._items:
            return self._items[name]
        lowered = name.lower()
        for player in self._items.values():
            if player.app_name.lower() == lowered or player.identity.lower() == lowered:
                return player
        return None

    @property
    def playing(self) -> list[Player]:
        """Players currently playing."""
        return [p for p in self._items.values() if p.is_playing]

    def _set_snapshot(self, states: list[PlayerState]) -> None:
        seen = set()
        for state in states:
            seen.add(state.bus_name)
            self._upsert(state)
        for bus_name in list(self._items):
            if bus_name not in seen:
                self._remove(bus_name)

    async def _sync_tracklists(self) -> None:
        """Fetch the tracklist of each supporting player (resync path).

        Failures only cost that player's tracklist (the cached one is kept);
        SSE ``player.tracklist.updated`` events keep it fresh afterwards.
        """
        for player in list(self._items.values()):
            if not player.state.tracklist_supported:
                continue
            try:
                player.tracklist = await self._hub.client.get_player_tracklist(player.bus_name)
            except OdioApiError:
                _LOGGER.debug("Tracklist fetch failed for %s", player.bus_name, exc_info=True)
                continue
            self._notifier.notify(TRACKLIST, player)

    def _upsert(self, state: PlayerState) -> Player:
        # Old servers omit position_updated_at; stamp receipt so extrapolation works.
        if state.position is not None and state.position_updated_at is None:
            state.position_updated_at = datetime.now(UTC)
        player = self._items.get(state.bus_name)
        if player is None:
            player = Player(self._hub, state)
            self._items[state.bus_name] = player
            self._notifier.notify(ADDED, player)
        else:
            player.state = state
            player.available = True
            self._notifier.notify(UPDATED, player)
        return player

    def _remove(self, bus_name: str) -> None:
        player = self._items.pop(bus_name, None)
        if player is not None:
            player.available = False
            player.state.playback_status = PlaybackStatus.STOPPED
            self._notifier.notify(REMOVED, player)

    def _handle_event(self, event: OdioEvent) -> None:
        if event.type in (EVENT_PLAYER_UPDATED, EVENT_PLAYER_ADDED):
            for item in _as_list(event.data):
                # player.* events are wrapped in a {data, emitted_at} envelope
                inner = item.get("data")
                if not isinstance(inner, dict):
                    inner = item
                self._upsert(PlayerState.from_dict(inner))
        elif event.type == EVENT_PLAYER_REMOVED:
            for item in _as_list(event.data):
                self._remove(item.get("bus_name", ""))
        elif event.type == EVENT_PLAYER_POSITION:
            for item in _as_list(event.data):
                player = self._items.get(item.get("bus_name", ""))
                if player is None or not isinstance(item.get("position"), int):
                    continue
                player.state.position = item["position"]
                emitted = item.get("emitted_at")
                if isinstance(emitted, (int, float)):
                    player.state.position_updated_at = datetime.fromtimestamp(emitted / 1000, tz=UTC)
                else:
                    player.state.position_updated_at = datetime.now(UTC)
                self._notifier.notify(POSITION, player)
        elif event.type == EVENT_PLAYER_TRACKLIST:
            for item in _as_list(event.data):
                player = self._items.get(item.get("bus_name", ""))
                if player is None:
                    continue
                # A tracklist event implies support, even if the initial
                # snapshot predated the player advertising it.
                player.state.tracklist_supported = True
                player.tracklist = TracklistState.from_dict(item)
                self._notifier.notify(TRACKLIST, player)
