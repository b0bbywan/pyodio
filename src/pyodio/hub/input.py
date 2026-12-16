"""Remote controls: input devices, key bindings and key presses."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from ..models import InputBinding, InputDeviceState, InputDeviceStatus, InputKeyEvent, InputStatus
from ..sse import OdioEvent
from ._base import ADDED, REMOVED, UPDATED, ChangeListener, EntityMap, _as_list, _Notifier

if TYPE_CHECKING:
    from .core import OdioHub

EVENT_INPUT_KEY = "input.key"
EVENT_INPUT_UPDATED = "input.updated"


class InputDevice:
    """A remote-control device handled by the node (IR, HDMI-CEC, GPIO, forced)."""

    def __init__(self, hub: OdioHub, state: InputDeviceState) -> None:
        self._hub = hub
        self.state = state

    def __repr__(self) -> str:
        return f"<InputDevice {self.name!r} kind={self.kind} status={self.status}>"

    @property
    def path(self) -> str:
        return self.state.path

    @property
    def name(self) -> str:
        return self.state.name

    @property
    def kind(self) -> str:
        """``ir``, ``cec``, ``gpio`` or ``forced`` (see :class:`InputDeviceKind`)."""
        return self.state.kind

    @property
    def status(self) -> str:
        """``opening``, ``active`` or ``denied`` (see :class:`InputDeviceStatus`)."""
        return self.state.status

    @property
    def active(self) -> bool:
        return self.state.status == InputDeviceStatus.ACTIVE


class Input:
    """Remote controls handled by the node: devices, key bindings, key presses."""

    def __init__(self, hub: OdioHub) -> None:
        self._hub = hub
        self._notifier = _Notifier()
        self._key_notifier = _Notifier()
        self.devices: EntityMap[InputDevice] = EntityMap()
        self.bindings: list[InputBinding] = []

    def on_change(self, listener: ChangeListener) -> Callable[[], None]:
        """Subscribe to device changes: listener(change, device)."""
        return self._notifier.subscribe(listener)

    def on_key(self, listener: Callable[[InputKeyEvent], None]) -> Callable[[], None]:
        """Subscribe to bound keys pressed or released: listener(event).

        Only keys with a binding are published by the server, and held-key
        auto-repeat is not.
        """
        return self._key_notifier.subscribe(lambda _change, event: listener(event))

    def _set_status(self, status: InputStatus) -> None:
        self.bindings = list(status.bindings)
        self._merge(status.devices, notify_unchanged=True)

    def _clear(self) -> None:
        """Drop devices and bindings: the backend is disabled on the server."""
        self._set_status(InputStatus())

    def _merge(self, states: list[InputDeviceState], *, notify_unchanged: bool) -> None:
        seen = set()
        for state in states:
            seen.add(state.path)
            device = self.devices._items.get(state.path)
            if device is None:
                device = InputDevice(self._hub, state)
                self.devices._items[state.path] = device
                self._notifier.notify(ADDED, device)
            elif notify_unchanged or device.state != state:
                device.state = state
                self._notifier.notify(UPDATED, device)
        for path in list(self.devices._items):
            if path not in seen:
                self._notifier.notify(REMOVED, self.devices._items.pop(path))

    def _handle_event(self, event: OdioEvent) -> None:
        if event.type == EVENT_INPUT_UPDATED:
            # Carries the full device list: only report what changed.
            self._merge([InputDeviceState.from_dict(d) for d in _as_list(event.data)], notify_unchanged=False)
        elif event.type == EVENT_INPUT_KEY:
            for item in _as_list(event.data):
                self._key_notifier.notify(EVENT_INPUT_KEY, InputKeyEvent.from_dict(item))
