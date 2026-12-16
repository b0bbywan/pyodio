"""Audio server: master volume, application streams, outputs and processing."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from ..models import (
    AudioClientState,
    AudioOutputState,
    AudioServerState,
    AudioSnapshot,
    ProcessingFeatureState,
    ProcessingStatus,
)
from ..sse import OdioEvent
from ._base import ADDED, REMOVED, UPDATED, ChangeListener, EntityMap, _as_list, _Notifier

if TYPE_CHECKING:
    from .core import OdioHub

EVENT_AUDIO_UPDATED = "audio.updated"
EVENT_AUDIO_REMOVED = "audio.removed"
EVENT_AUDIO_OUTPUT_UPDATED = "audio.output.updated"
EVENT_AUDIO_OUTPUT_REMOVED = "audio.output.removed"
EVENT_AUDIO_PROCESSING = "audio.processing.updated"


class AudioClient:
    """A live per-application audio stream."""

    def __init__(self, hub: OdioHub, state: AudioClientState) -> None:
        self._hub = hub
        self.state = state

    def __repr__(self) -> str:
        return f"<AudioClient {self.name!r} volume={self.volume:.2f} muted={self.muted}>"

    @property
    def name(self) -> str:
        return self.state.name

    @property
    def app(self) -> str:
        return self.state.app

    @property
    def volume(self) -> float:
        return self.state.volume

    @property
    def muted(self) -> bool:
        return self.state.muted

    @property
    def corked(self) -> bool:
        return self.state.corked

    @property
    def is_remote(self) -> bool:
        """Whether the stream comes from another host than the odio server."""
        host = self.state.host
        return bool(host) and host != self._hub.server.hostname

    async def set_volume(self, volume: float) -> None:
        await self._hub.client.set_client_volume(self.name, volume)

    async def toggle_mute(self) -> None:
        await self._hub.client.toggle_client_mute(self.name)

    async def set_muted(self, muted: bool) -> None:
        """Reach the desired mute state (the server only supports toggling)."""
        if self.state.muted != muted:
            await self.toggle_mute()


class AudioOutput:
    """A live audio output device (sink)."""

    def __init__(self, hub: OdioHub, state: AudioOutputState) -> None:
        self._hub = hub
        self.state = state

    def __repr__(self) -> str:
        return f"<AudioOutput {self.name!r} default={self.is_default}>"

    @property
    def name(self) -> str:
        return self.state.name

    @property
    def description(self) -> str:
        return self.state.description

    @property
    def volume(self) -> float:
        return self.state.volume

    @property
    def muted(self) -> bool:
        return self.state.muted

    @property
    def is_default(self) -> bool:
        return self.state.default

    async def set_volume(self, volume: float) -> None:
        await self._hub.client.set_output_volume(self.name, volume)

    async def toggle_mute(self) -> None:
        await self._hub.client.toggle_output_mute(self.name)

    async def set_muted(self, muted: bool) -> None:
        """Reach the desired mute state (the server only supports toggling)."""
        if self.state.muted != muted:
            await self.toggle_mute()

    async def make_default(self) -> None:
        await self._hub.client.set_default_output(self.name)


class ProcessingFeature:
    """A live audio processing feature (odio-api 0.19+): mono, network_sink, zeroconf_discover."""

    def __init__(self, hub: OdioHub, state: ProcessingFeatureState) -> None:
        self._hub = hub
        self.state = state

    def __repr__(self) -> str:
        return f"<ProcessingFeature {self.name!r} status={self.status}>"

    @property
    def name(self) -> str:
        return self.state.name

    @property
    def status(self) -> str:
        """``disabled``, ``active`` or ``error`` (see :class:`ProcessingStatus`)."""
        return self.state.status

    @property
    def active(self) -> bool:
        return self.state.status == ProcessingStatus.ACTIVE

    @property
    def error(self) -> str:
        """Why the feature is in ``error`` status, empty otherwise."""
        return self.state.error

    async def enable(self) -> None:
        await self._hub.client.enable_processing(self.name)

    async def disable(self) -> None:
        await self._hub.client.disable_processing(self.name)

    async def set_enabled(self, enabled: bool) -> None:
        await (self.enable() if enabled else self.disable())


class Audio:
    """Live audio state: master volume, application streams, outputs and processing."""

    def __init__(self, hub: OdioHub) -> None:
        self._hub = hub
        self._notifier = _Notifier()
        self.server: AudioServerState | None = None
        self.clients: EntityMap[AudioClient] = EntityMap()
        self.outputs: EntityMap[AudioOutput] = EntityMap()
        # Empty when the server has no audio processing configured.
        self.processing: EntityMap[ProcessingFeature] = EntityMap()

    def on_change(self, listener: ChangeListener) -> Callable[[], None]:
        """Subscribe to audio changes: listener(change, client_output_or_processing_feature)."""
        return self._notifier.subscribe(listener)

    @property
    def kind(self) -> str:
        """``"pulseaudio"`` or ``"pipewire"``."""
        return self.server.kind if self.server else ""

    @property
    def default_output(self) -> AudioOutput | None:
        for output in self.outputs.values():
            if output.is_default:
                return output
        return None

    @property
    def volume(self) -> float | None:
        """Master volume; tracks the default output live, falls back to the snapshot."""
        default = self.default_output
        if default is not None:
            return default.volume
        return self.server.volume if self.server else None

    @property
    def muted(self) -> bool | None:
        default = self.default_output
        if default is not None:
            return default.muted
        return self.server.muted if self.server else None

    async def set_volume(self, volume: float) -> None:
        """Set the master volume (0.0–1.0)."""
        await self._hub.client.set_master_volume(volume)

    async def toggle_mute(self) -> None:
        await self._hub.client.toggle_master_mute()

    async def set_muted(self, muted: bool) -> None:
        """Reach the desired master mute state (the server only supports toggling)."""
        current = self.muted
        if current is None:
            current = (await self._hub.client.get_audio_server()).muted
        if current != muted:
            await self.toggle_mute()

    def _set_snapshot(self, snapshot: AudioSnapshot, server: AudioServerState | None) -> None:
        self.server = server or AudioServerState(kind=snapshot.kind)
        self._merge(self.clients, snapshot.clients, AudioClient)
        self._merge(self.outputs, snapshot.outputs, AudioOutput)
        self._merge(self.processing, snapshot.processing, ProcessingFeature)

    def _clear(self) -> None:
        """Drop everything: the backend is disabled on the server."""
        self.server = None
        for entities in (self.clients, self.outputs, self.processing):
            for name in list(entities._items):
                self._notifier.notify(REMOVED, entities._items.pop(name))

    def _merge(self, entities: EntityMap[Any], states: list[Any], factory: type) -> None:
        seen = set()
        for state in states:
            seen.add(state.name)
            self._upsert(entities, state, factory)
        for name in list(entities._items):
            if name not in seen:
                self._notifier.notify(REMOVED, entities._items.pop(name))

    def _upsert(self, entities: EntityMap[Any], state: Any, factory: type) -> Any:
        entity = entities._items.get(state.name)
        if entity is None:
            entity = factory(self._hub, state)
            entities._items[state.name] = entity
            self._notifier.notify(ADDED, entity)
        else:
            entity.state = state
            self._notifier.notify(UPDATED, entity)
        return entity

    def _handle_event(self, event: OdioEvent) -> None:
        if event.type == EVENT_AUDIO_UPDATED:
            for item in _as_list(event.data):
                self._upsert(self.clients, AudioClientState.from_dict(item), AudioClient)
        elif event.type == EVENT_AUDIO_REMOVED:
            for item in _as_list(event.data):
                entity = self.clients._items.pop(item.get("name", ""), None)
                if entity is not None:
                    self._notifier.notify(REMOVED, entity)
        elif event.type == EVENT_AUDIO_OUTPUT_UPDATED:
            for item in _as_list(event.data):
                self._upsert(self.outputs, AudioOutputState.from_dict(item), AudioOutput)
        elif event.type == EVENT_AUDIO_OUTPUT_REMOVED:
            for item in _as_list(event.data):
                output = self.outputs._items.pop(item.get("name", ""), None)
                if output is not None:
                    self._notifier.notify(REMOVED, output)
        elif event.type == EVENT_AUDIO_PROCESSING:
            # Carries only the features whose state changed.
            for item in _as_list(event.data):
                self._upsert(self.processing, ProcessingFeatureState.from_dict(item), ProcessingFeature)
