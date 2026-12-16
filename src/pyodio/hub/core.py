"""The hub itself: connection, resync and event dispatch."""

from __future__ import annotations

from collections.abc import Callable
from typing import Self

import aiohttp

from ..exceptions import OdioApiError, OdioError
from ..models import Backends, ServerInfo, ServiceState
from ..rest import DEFAULT_BASE_URL, DEFAULT_TIMEOUT, OdioClient
from ..sse import DEFAULT_KEEPALIVE, EventStream, OdioEvent
from ._base import _Notifier
from .audio import Audio
from .bluetooth import Bluetooth
from .input import Input
from .players import Players
from .power import Power
from .services import Services
from .upgrade import Upgrade


class OdioHub:
    """Stateful, event-driven client for an odio-api server.

    Usage::

        async with OdioHub("http://odio.local:8018") as odio:
            ...

    or explicitly::

        odio = OdioHub("http://odio.local:8018")
        await odio.connect()
        ...
        await odio.close()
    """

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        session: aiohttp.ClientSession | None = None,
        *,
        keepalive: int = DEFAULT_KEEPALIVE,
        request_timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.client = OdioClient(base_url, session, request_timeout=request_timeout)
        self._stream = EventStream(self.client, keepalive=keepalive, on_connected=self._resync)
        self._stream.add_event_listener(self._handle_event)
        self._server: ServerInfo | None = None
        self._event_notifier = _Notifier()

        self.players = Players(self)
        self.audio = Audio(self)
        self.services = Services(self)
        self.bluetooth = Bluetooth(self)
        self.input = Input(self)
        self.power = Power(self)
        self.upgrade = Upgrade(self)

    async def __aenter__(self) -> Self:
        return await self.connect()

    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()

    @property
    def server(self) -> ServerInfo:
        """Server identity and enabled backends (available after connect)."""
        if self._server is None:
            raise OdioError("Hub is not connected yet, call connect() first")
        return self._server

    @property
    def backends(self) -> Backends:
        return self.server.backends

    @property
    def connected(self) -> bool:
        """Whether the live event stream is currently established."""
        return self._stream.connected

    def on_event(self, listener: Callable[[OdioEvent], None]) -> Callable[[], None]:
        """Subscribe to every raw SSE event; returns an unsubscribe callable."""
        return self._stream.add_event_listener(listener)

    def on_connection_change(self, listener: Callable[[bool], None]) -> Callable[[], None]:
        """Subscribe to event-stream connectivity changes (True/False)."""
        return self._stream.add_connection_listener(listener)

    async def connect(self) -> Self:
        """Fetch the initial state and start the live event stream."""
        try:
            await self._resync()
            await self._stream.start()
        except BaseException:
            await self.close()
            raise
        return self

    async def start(self) -> OdioHub:
        """Start the live event stream without blocking on an initial sync.

        State fills in via the resync that runs when the stream first
        connects; until then :attr:`server` raises. Useful when the server
        may be down at startup and the caller holds cached state.
        """
        await self._stream.start()
        return self

    async def close(self) -> None:
        """Stop the event stream and release resources."""
        await self._stream.stop()
        await self.client.close()

    async def _resync(self) -> None:
        """Full state refresh — run at connect and after every SSE reconnect."""
        self._server = await self.client.get_server_info()
        backends = self._server.backends

        # A backend can be turned off across a server restart: its domain is
        # then emptied rather than left showing the last state it mirrored.
        if backends.mpris:
            self.players._set_snapshot(await self.client.get_players())
            await self.players._sync_tracklists()
        else:
            self.players._set_snapshot([])
        if backends.pulseaudio:
            server_state = await self.client.get_audio_server()
            self.audio._set_snapshot(await self.client.get_audio(), server_state)
        else:
            self.audio._clear()
        services: list[ServiceState] = []
        if backends.systemd:
            try:
                services = await self.client.get_services()
            except OdioApiError as err:
                # /services only exists when units are configured
                if err.status != 404:
                    raise
        self.services._set_snapshot(services)
        if backends.bluetooth:
            self.bluetooth._set_state(await self.client.get_bluetooth())
        else:
            self.bluetooth._clear()
        if backends.input:
            self.input._set_status(await self.client.get_input())
        else:
            self.input._clear()
        if backends.power:
            try:
                self.power._set_capabilities(await self.client.get_power_capabilities())
            except OdioError:
                # Optional decoration — a hung /power must not abort the resync.
                self.power._set_capabilities(None)
        else:
            self.power._clear()
        if backends.upgrade:
            self.upgrade._set_status(await self.client.get_upgrade())
        else:
            self.upgrade._clear()

    def _handle_event(self, event: OdioEvent) -> None:
        if event.type.startswith("player."):
            self.players._handle_event(event)
        elif event.type.startswith("audio."):
            self.audio._handle_event(event)
        elif event.type.startswith("service."):
            self.services._handle_event(event)
        elif event.type.startswith("bluetooth."):
            self.bluetooth._handle_event(event)
        elif event.type.startswith("input."):
            self.input._handle_event(event)
        elif event.type.startswith("power."):
            self.power._handle_event(event)
        elif event.type.startswith("upgrade."):
            self.upgrade._handle_event(event)


class _HubConnection:
    """Awaitable and async-context-manager wrapper returned by :func:`connect`."""

    def __init__(self, hub: OdioHub) -> None:
        self._hub = hub

    def __await__(self):  # type: ignore[no-untyped-def]
        return self._hub.connect().__await__()

    async def __aenter__(self) -> OdioHub:
        return await self._hub.connect()

    async def __aexit__(self, *exc_info: object) -> None:
        await self._hub.close()


def connect(
    base_url: str = DEFAULT_BASE_URL,
    session: aiohttp.ClientSession | None = None,
    *,
    keepalive: int = DEFAULT_KEEPALIVE,
    request_timeout: float = DEFAULT_TIMEOUT,
) -> _HubConnection:
    """Connect to an odio-api server and return a live :class:`OdioHub`.

    Both styles work::

        odio = await pyodio.connect(url)      # remember to await odio.close()
        async with pyodio.connect(url) as odio:
            ...
    """
    return _HubConnection(OdioHub(base_url, session, keepalive=keepalive, request_timeout=request_timeout))
