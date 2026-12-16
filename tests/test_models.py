"""Model parsing tests."""

from datetime import UTC, datetime

from conftest import BLUETOOTH_STATE, PLAYER_SPOTIFY, SERVICE_MPD, TRACKLIST_SPOTIFY, UPGRADE_STATUS

from pyodio.models import (
    AudioSnapshot,
    BluetoothState,
    InputKeyEvent,
    InputStatus,
    KeyState,
    PlayerState,
    PowerCapabilities,
    ProcessingFeatureState,
    ProcessingStatus,
    ServerInfo,
    ServiceState,
    TracklistState,
    UpgradeStatus,
)


def test_server_info():
    info = ServerInfo.from_dict(
        {
            "hostname": "box",
            "os_platform": "linux/arm64",
            "api_version": "1.0.0",
            "backends": {"mpris": True, "pulseaudio": True},
        }
    )
    assert info.hostname == "box"
    assert info.backends.mpris is True
    assert info.backends.bluetooth is False


def test_power_capabilities_reboot_required():
    power = PowerCapabilities.from_dict(
        {"reboot": True, "power_off": True, "reboot_required": True, "reboot_required_by": ["linux-image", "libc6"]}
    )
    assert power.reboot_required is True
    assert power.reboot_required_by == ["linux-image", "libc6"]


def test_power_capabilities_pre_reboot_required_server():
    # odio-api < 0.18.2 only sends the two capabilities.
    power = PowerCapabilities.from_dict({"reboot": True, "power_off": False})
    assert power.reboot is True
    assert power.reboot_required is False
    assert power.reboot_required_by == []


def test_processing_feature_state():
    feature = ProcessingFeatureState.from_dict({"name": "mono", "state": "error", "error": "no default sink"})
    assert feature.name == "mono"
    assert feature.status == ProcessingStatus.ERROR
    assert feature.error == "no default sink"
    assert ProcessingFeatureState.from_dict({"name": "mono"}).status == ProcessingStatus.DISABLED


def test_audio_snapshot_without_processing():
    # Servers without processing configured (or < 0.19) omit the key.
    assert AudioSnapshot.from_dict({"kind": "pulseaudio", "clients": [], "outputs": []}).processing == []


def test_backends_input():
    assert ServerInfo.from_dict({"backends": {"input": True}}).backends.input is True
    assert ServerInfo.from_dict({"backends": {}}).backends.input is False


def test_input_status():
    status = InputStatus.from_dict(
        {
            "devices": [{"path": "/dev/input/event2", "name": "K400", "kind": "forced", "state": "denied"}],
            "bindings": [{"key": "KEY_RED", "action": "service.restart", "unit": "kodi.service"}],
        }
    )
    device = status.devices[0]
    assert (device.path, device.name, device.kind, device.status) == ("/dev/input/event2", "K400", "forced", "denied")
    assert status.bindings[0].unit == "kodi.service"
    assert InputStatus.from_dict({"devices": None, "bindings": None}) == InputStatus()


def test_input_key_event():
    event = InputKeyEvent.from_dict(
        {"device": "K400", "key": "KEY_PLAYPAUSE", "code": 164, "state": "released", "action": "player.playpause"}
    )
    assert event.code == 164
    assert event.state == KeyState.RELEASED
    assert not event.pressed


def test_player_state_full():
    player = PlayerState.from_dict(PLAYER_SPOTIFY)
    assert player.bus_name == "org.mpris.MediaPlayer2.spotify"
    assert player.app_name == "spotify"
    assert player.is_playing
    assert player.title == "Song One"
    assert player.artist == "Some Artist"
    assert player.album == "Some Album"
    assert player.art_url == "https://example.org/cover.jpg"
    assert player.track_id == "/org/mpris/track/1"
    assert player.duration == 180_000_000
    assert player.position == 30_000_000
    assert player.position_updated_at == datetime(2026, 7, 11, 10, 0, tzinfo=UTC)
    assert player.capabilities.can_seek is True


def test_player_state_minimal():
    player = PlayerState.from_dict({"bus_name": "org.mpris.MediaPlayer2.vlc"})
    assert player.app_name == "vlc"
    assert player.playback_status == "Stopped"
    assert not player.is_playing
    assert player.title is None
    assert player.duration is None
    assert player.volume is None
    assert player.position_updated_at is None
    assert player.capabilities.can_play is False


def test_player_state_bad_length_metadata():
    player = PlayerState.from_dict({"bus_name": "x", "metadata": {"mpris:length": "not-a-number"}})
    assert player.duration is None


def test_player_state_tracklist_supported():
    assert PlayerState.from_dict(PLAYER_SPOTIFY).tracklist_supported is True
    assert PlayerState.from_dict({"bus_name": "x"}).tracklist_supported is False


def test_tracklist_state():
    tracklist = TracklistState.from_dict(TRACKLIST_SPOTIFY)
    assert tracklist.can_edit_tracks is True
    assert [t.track_id for t in tracklist.tracks] == ["/org/mpris/track/1", "/org/mpris/track/2"]
    first = tracklist.tracks[0]
    assert first.title == "Song One"
    assert first.artist == "Some Artist"
    assert first.duration == 180_000_000
    assert tracklist.tracks[1].duration is None


def test_tracklist_state_minimal():
    tracklist = TracklistState.from_dict({})
    assert tracklist.can_edit_tracks is False
    assert tracklist.tracks == []


def test_service_state_key():
    service = ServiceState.from_dict(SERVICE_MPD)
    assert service.key == "user/mpd.service"
    assert service.running is True


def test_bluetooth_state():
    state = BluetoothState.from_dict(BLUETOOTH_STATE)
    assert state.powered is True
    assert state.pairing_until is None
    assert state.known_devices[0].address == "AA:BB:CC:DD:EE:FF"
    assert state.known_devices[0].paired is True


def test_bluetooth_pairing_until():
    state = BluetoothState.from_dict({"pairing_active": True, "pairing_until": "2026-07-11T10:05:00Z"})
    assert state.pairing_active is True
    assert state.pairing_until == datetime(2026, 7, 11, 10, 5, tzinfo=UTC)


def test_upgrade_status():
    status = UpgradeStatus.from_dict(UPGRADE_STATUS)
    assert status.upgrade_available is True
    assert status.current == "1.0.0"
    assert status.latest == "1.1.0"
    assert status.run.state == "idle"
    assert not status.run.running
    assert status.can_upgrade is True


def test_upgrade_status_running():
    status = UpgradeStatus.from_dict(
        {"current": "1.0.0", "run": {"state": "running", "percent": 40, "step": "download"}}
    )
    assert status.run.running
    assert status.run.percent == 40
    assert status.run.step == "download"
