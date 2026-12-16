"""High-level OdioHub tests: live state, events, commands."""

from datetime import UTC, datetime, timedelta

from conftest import AUDIO_PROCESSING, PLAYER_SPOTIFY, eventually

import pyodio
from pyodio import OdioHub, OdioTimeoutError


async def test_connect_populates_state(fake):
    async with pyodio.connect(fake.url) as odio:
        assert odio.server.hostname == "odio-server"
        assert odio.backends.mpris is True

        assert set(odio.players) == {"org.mpris.MediaPlayer2.spotify"}
        player = odio.players.find("spotify")
        assert player is not None
        assert player.title == "Song One"
        assert player.is_playing
        assert odio.players.playing == [player]

        assert odio.audio.kind == "pipewire"
        assert odio.audio.clients["Playback Stream"].app == "Music Player Daemon"
        assert odio.audio.default_output.name.startswith("alsa_output.pci")
        assert odio.audio.volume == 0.5

        assert odio.services.find("mpd.service").running is True
        assert odio.bluetooth.powered is True
        assert odio.bluetooth.devices["AA:BB:CC:DD:EE:FF"].paired is True
        assert odio.power.can_reboot and not odio.power.can_power_off
        assert odio.upgrade.available is True
        assert odio.upgrade.latest_version == "1.1.0"


async def test_await_style_connect(fake):
    odio = await pyodio.connect(fake.url)
    assert odio.server.hostname == "odio-server"
    await odio.close()


async def test_player_commands_and_cover(fake):
    async with pyodio.connect(fake.url) as odio:
        player = odio.players.find("Spotify")  # by identity, case-insensitive
        await player.play_pause()
        await player.set_position(5_000_000)  # track_id auto-filled
        assert player.cover_url == (
            f"{fake.url}/players/org.mpris.MediaPlayer2.spotify/cover"
            "?t=%2Forg%2Fmpris%2Ftrack%2F1&a=https%3A%2F%2Fexample.org%2Fcover.jpg"
        )

    assert ("POST", "/players/org.mpris.MediaPlayer2.spotify/play_pause", None) in fake.requests
    assert (
        "POST",
        "/players/org.mpris.MediaPlayer2.spotify/position",
        {"position": 5_000_000, "track_id": "/org/mpris/track/1"},
    ) in fake.requests


async def test_player_events_update_state(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        changes = []
        odio.players.on_change(lambda change, p: changes.append((change, p.bus_name)))

        paused = dict(PLAYER_SPOTIFY, playback_status="Paused")
        fake.push("player.updated", {"data": paused, "emitted_at": 1770000000000})
        await eventually(lambda: not odio.players.find("spotify").is_playing)

        fake.push(
            "player.added",
            {"data": {"bus_name": "org.mpris.MediaPlayer2.vlc", "identity": "VLC"}, "emitted_at": 1770000000000},
        )
        await eventually(lambda: "org.mpris.MediaPlayer2.vlc" in odio.players)

        vlc = odio.players["org.mpris.MediaPlayer2.vlc"]
        fake.push("player.removed", {"bus_name": "org.mpris.MediaPlayer2.vlc"})
        await eventually(lambda: "org.mpris.MediaPlayer2.vlc" not in odio.players)
        assert vlc.available is False

        assert ("updated", "org.mpris.MediaPlayer2.spotify") in changes
        assert ("added", "org.mpris.MediaPlayer2.vlc") in changes
        assert ("removed", "org.mpris.MediaPlayer2.vlc") in changes


async def test_player_position_beacon(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        emitted_ms = int(datetime.now(UTC).timestamp() * 1000)
        fake.push(
            "player.position",
            [
                {
                    "bus_name": "org.mpris.MediaPlayer2.spotify",
                    "track_id": "/org/mpris/track/1",
                    "position": 60_000_000,
                    "emitted_at": emitted_ms,
                },
            ],
        )
        player = odio.players.find("spotify")
        await eventually(lambda: player.state.position == 60_000_000)
        # Extrapolated position is at or after the beacon, but within the track.
        assert 60_000_000 <= player.position <= player.duration


async def test_connect_populates_tracklist(fake):
    async with pyodio.connect(fake.url) as odio:
        player = odio.players.find("spotify")
        assert player.tracklist_supported is True
        assert player.can_edit_tracks is True
        assert [t.title for t in player.tracks] == ["Song One", "Song Two"]
        assert player.current_track.track_id == "/org/mpris/track/1"


async def test_tracklist_event_updates_state(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        changes = []
        odio.players.on_change(lambda change, p: changes.append((change, p.bus_name)))

        fake.push(
            "player.tracklist.updated",
            {
                "bus_name": "org.mpris.MediaPlayer2.spotify",
                "can_edit_tracks": False,
                "tracks": [{"track_id": "/org/mpris/track/9", "metadata": {"xesam:title": "Song Nine"}}],
                "emitted_at": 1770000000000,
            },
        )
        player = odio.players.find("spotify")
        await eventually(lambda: [t.track_id for t in player.tracks] == ["/org/mpris/track/9"])
        assert player.can_edit_tracks is False
        assert ("tracklist", "org.mpris.MediaPlayer2.spotify") in changes

        # A player.updated event replaces the state but keeps the tracklist.
        fake.push(
            "player.updated", {"data": dict(PLAYER_SPOTIFY, playback_status="Paused"), "emitted_at": 1770000000000}
        )
        await eventually(lambda: not player.is_playing)
        assert [t.title for t in player.tracks] == ["Song Nine"]


async def test_tracklist_event_implies_support(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        fake.push(
            "player.added",
            {"data": {"bus_name": "org.mpris.MediaPlayer2.vlc", "identity": "VLC"}, "emitted_at": 1770000000000},
        )
        await eventually(lambda: "org.mpris.MediaPlayer2.vlc" in odio.players)
        vlc = odio.players["org.mpris.MediaPlayer2.vlc"]
        assert vlc.tracklist_supported is False

        fake.push(
            "player.tracklist.updated",
            {
                "bus_name": "org.mpris.MediaPlayer2.vlc",
                "can_edit_tracks": True,
                "tracks": [],
                "emitted_at": 1770000000000,
            },
        )
        await eventually(lambda: vlc.tracklist_supported)
        assert vlc.tracks == []


async def test_tracklist_commands(fake):
    async with pyodio.connect(fake.url) as odio:
        player = odio.players.find("spotify")
        first = player.tracks[0]
        await player.go_to(player.tracks[1])
        await player.add_track("file:///music/song.flac", after_track=first, set_as_current=True)
        await player.remove_track("/org/mpris/track/1")

    prefix = "/players/org.mpris.MediaPlayer2.spotify/tracklist"
    assert ("POST", f"{prefix}/goto/%2Forg%2Fmpris%2Ftrack%2F2", None) in fake.requests
    assert (
        "POST",
        f"{prefix}/add",
        {"uri": "file:///music/song.flac", "after_track": "/org/mpris/track/1", "set_as_current": True},
    ) in fake.requests
    assert ("POST", f"{prefix}/remove/%2Forg%2Fmpris%2Ftrack%2F1", None) in fake.requests


async def test_refresh_tracklist(fake):
    async with pyodio.connect(fake.url) as odio:
        player = odio.players.find("spotify")
        fake.tracklists[player.bus_name] = {"can_edit_tracks": True, "tracks": []}
        tracklist = await player.refresh_tracklist()
        assert tracklist.tracks == []
        assert player.tracks == []


async def test_tracklist_fetch_failure_is_tolerated(fake):
    # Old servers advertise support in /players but predate /tracklist.
    fake.tracklists.clear()
    async with pyodio.connect(fake.url) as odio:
        player = odio.players.find("spotify")
        assert player.tracklist_supported is True
        assert player.tracklist is None
        assert player.tracks == []
        assert player.can_edit_tracks is False
        assert player.current_track is None


async def test_position_extrapolation_while_playing(fake):
    async with pyodio.connect(fake.url) as odio:
        player = odio.players.find("spotify")
        player.state.position = 30_000_000
        player.state.position_updated_at = datetime.now(UTC) - timedelta(seconds=10)
        assert 39_000_000 <= player.position <= 41_000_000

        player.state.playback_status = "Paused"
        assert player.position == 30_000_000


async def test_audio_events_and_set_muted(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        client = odio.audio.clients["Playback Stream"]

        # set_muted is a no-op when already in the desired state
        await client.set_muted(False)
        assert not any(path.endswith("/mute") for _, path, _ in fake.requests)
        await client.set_muted(True)
        assert ("POST", "/audio/clients/Playback%20Stream/mute", None) in fake.requests

        fake.push("audio.updated", {"id": 7, "name": "Playback Stream", "muted": True, "volume": 0.6})
        await eventually(lambda: client.muted)

        fake.push(
            "audio.output.updated",
            {"id": 2, "name": "alsa_output.usb-DAC.analog-stereo", "volume": 0.9, "default": True},
        )
        fake.push(
            "audio.output.updated",
            {"id": 1, "name": "alsa_output.pci-0000_00_1f.3.analog-stereo", "volume": 0.5, "default": False},
        )
        await eventually(lambda: odio.audio.default_output.name == "alsa_output.usb-DAC.analog-stereo")
        assert odio.audio.volume == 0.9

        fake.push("audio.removed", {"name": "Playback Stream"})
        await eventually(lambda: "Playback Stream" not in odio.audio.clients)


async def test_audio_processing_not_configured(fake):
    async with pyodio.connect(fake.url) as odio:
        assert len(odio.audio.processing) == 0


async def test_audio_processing(fake):
    fake.audio_processing = [dict(f) for f in AUDIO_PROCESSING]
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        assert set(odio.audio.processing) == {"mono", "network_sink", "zeroconf_discover"}
        mono = odio.audio.processing["mono"]
        assert not mono.active and mono.status == "disabled"
        assert odio.audio.processing["network_sink"].active
        assert odio.audio.processing["zeroconf_discover"].error == "module-zeroconf-discover failed to load"

        await mono.set_enabled(True)
        await odio.audio.processing["network_sink"].disable()
        assert ("POST", "/audio/processing/mono/enable", None) in fake.requests
        assert ("POST", "/audio/processing/network_sink/disable", None) in fake.requests

        log = []
        odio.audio.on_change(lambda change, entity: log.append((change, entity.name)))
        # The event only carries the features that changed.
        fake.push("audio.processing.updated", [{"name": "mono", "state": "active"}])
        await eventually(lambda: mono.active)
        assert log == [("updated", "mono")]
        assert odio.audio.processing["network_sink"].active  # untouched

        # A feature dropped from the server config disappears on resync.
        fake.audio_processing = [{"name": "mono", "state": "active"}]
        await odio._resync()
        assert set(odio.audio.processing) == {"mono"}
        assert ("removed", "network_sink") in log
        assert odio.audio.processing["mono"] is mono  # same entity, updated in place


async def test_input_snapshot(fake):
    async with pyodio.connect(fake.url) as odio:
        assert odio.backends.input is True
        assert set(odio.input.devices) == {"/dev/input/event0", "/dev/input/event2"}
        cec = odio.input.devices["/dev/input/event0"]
        assert (cec.name, cec.kind, cec.status, cec.active) == ("vc4-hdmi", "cec", "active", True)
        assert [(b.key, b.action, b.unit) for b in odio.input.bindings] == [
            ("KEY_PLAYPAUSE", "player.playpause", ""),
            ("KEY_RED", "service.restart", "kodi.service"),
        ]


async def test_input_updated_events(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        cec = odio.input.devices["/dev/input/event0"]
        log = []
        odio.input.on_change(lambda change, device: log.append((change, device.path, device.status)))

        # Full list each time: a remote is plugged in and opening, the IR receiver is gone.
        fake.push(
            "input.updated",
            [
                {"path": "/dev/input/event0", "name": "vc4-hdmi", "kind": "cec", "state": "active"},
                {"path": "/dev/input/event5", "name": "K400", "kind": "forced", "state": "opening"},
            ],
        )
        await eventually(lambda: "/dev/input/event5" in odio.input.devices)
        assert "/dev/input/event2" not in odio.input.devices
        # The unchanged CEC adapter is not reported.
        assert sorted(log) == [("added", "/dev/input/event5", "opening"), ("removed", "/dev/input/event2", "active")]

        fake.push(
            "input.updated",
            [
                {"path": "/dev/input/event0", "name": "vc4-hdmi", "kind": "cec", "state": "active"},
                {"path": "/dev/input/event5", "name": "K400", "kind": "forced", "state": "denied"},
            ],
        )
        await eventually(lambda: odio.input.devices["/dev/input/event5"].status == "denied")
        assert log[-1] == ("updated", "/dev/input/event5", "denied")
        assert odio.input.devices["/dev/input/event0"] is cec

        fake.push("input.updated", [])
        await eventually(lambda: len(odio.input.devices) == 0)


async def test_input_disabled_after_restart(fake):
    async with pyodio.connect(fake.url) as odio:
        log = []
        odio.input.on_change(lambda change, device: log.append((change, device.path)))

        fake.server_info["backends"]["input"] = False
        await odio._resync()
        assert len(odio.input.devices) == 0
        assert odio.input.bindings == []
        assert sorted(log) == [("removed", "/dev/input/event0"), ("removed", "/dev/input/event2")]


async def test_input_key_events(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        keys = []
        unsubscribe = odio.input.on_key(lambda event: keys.append((event.key, event.pressed, event.action)))

        payload = {"device": "vc4-hdmi", "key": "KEY_PLAYPAUSE", "code": 164, "action": "player.playpause"}
        fake.push("input.key", dict(payload, state="pressed"))
        fake.push("input.key", dict(payload, state="released"))
        await eventually(lambda: len(keys) == 2)
        assert keys == [("KEY_PLAYPAUSE", True, "player.playpause"), ("KEY_PLAYPAUSE", False, "player.playpause")]

        unsubscribe()
        fake.push("input.key", dict(payload, state="pressed"))
        fake.push("input.updated", [])  # a later event proves the key one was dispatched
        await eventually(lambda: len(odio.input.devices) == 0)
        assert len(keys) == 2


async def test_master_set_muted_toggles(fake):
    async with pyodio.connect(fake.url) as odio:
        await odio.audio.set_muted(False)  # already unmuted → no request
        assert not any(path == "/audio/server/mute" for _, path, _ in fake.requests)
        await odio.audio.set_muted(True)
        assert ("POST", "/audio/server/mute", None) in fake.requests


async def test_service_events_and_commands(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        service = odio.services.find("mpd.service")
        await service.restart()
        assert ("POST", "/services/user/mpd.service/restart", None) in fake.requests

        fake.push(
            "service.updated",
            {"name": "mpd.service", "scope": "user", "running": False, "enabled": True, "exists": True},
        )
        await eventually(lambda: not service.running)


async def test_bluetooth_events_and_commands(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        fake.push("bluetooth.discovered", {"address": "11:22:33:44:55:66", "name": "New Speaker"})
        await eventually(lambda: "11:22:33:44:55:66" in odio.bluetooth.devices)

        device = odio.bluetooth.devices["11:22:33:44:55:66"]
        await device.connect()
        assert ("POST", "/bluetooth/connect", {"address": "11:22:33:44:55:66"}) in fake.requests

        fake.push("bluetooth.updated", dict(fake.bluetooth, scanning=True))
        await eventually(lambda: odio.bluetooth.scanning)


async def test_upgrade_progress_events(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        progress = []
        odio.upgrade.on_change(lambda change, u: progress.append((change, u.progress_percent)))

        fake.push("upgrade.progress", {"event": "begin", "total": 5})
        await eventually(lambda: odio.upgrade.in_progress)
        fake.push("upgrade.progress", {"event": "progress", "percent": 60, "step": "install"})
        await eventually(lambda: odio.upgrade.progress_percent == 60)
        # Raw script end is not authoritative: the run stays in progress...
        fake.push("upgrade.progress", {"event": "end", "success": True})
        await eventually(lambda: odio.upgrade.progress_percent == 100)
        assert odio.upgrade.in_progress
        # ...until the lifecycle snapshot lands; terminal "idle" means success.
        fake.push("upgrade.info", {"state": "idle", "origin": "systemd", "finished_at": "2026-07-11T09:05:00Z"})
        await eventually(lambda: not odio.upgrade.in_progress)
        assert odio.upgrade.status.run.state == "idle"
        assert odio.upgrade.available is False
        assert odio.upgrade.current_version == "1.1.0"

        fake.push("upgrade.info", {"current": "1.1.0", "latest": "1.1.0", "upgrade_available": False})
        await eventually(lambda: odio.upgrade.status.checked_at is None)
        assert odio.upgrade.status.can_upgrade is True  # preserved from snapshot


async def test_upgrade_lifecycle_failure_keeps_availability(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        log = []
        odio.upgrade.on_change(lambda change, u: log.append((change, u.progress_percent, u.status.run.state)))

        # A script run outside systemd is adopted from its socket stream:
        # same events, origin "socket".
        fake.push("upgrade.progress", {"event": "progress", "percent": 40, "step": "download"})
        await eventually(lambda: odio.upgrade.progress_percent == 40)
        # Lifecycle "running" keeps script-reported progress.
        fake.push("upgrade.info", {"state": "running", "origin": "socket"})
        fake.push("upgrade.info", {"state": "failed", "origin": "socket", "finished_at": "2026-07-11T09:05:00Z"})
        await eventually(lambda: not odio.upgrade.in_progress)
        assert ("updated", 40, "running") in log
        assert odio.upgrade.status.run.state == "failed"
        assert odio.upgrade.progress_percent is None
        assert odio.upgrade.available is True  # failed run changes nothing
        assert odio.upgrade.current_version == "1.0.0"


async def test_power_reboot_required(fake):
    fake.power = {"reboot": True, "power_off": False, "reboot_required": True, "reboot_required_by": ["linux-image"]}
    async with pyodio.connect(fake.url) as odio:
        assert odio.power.reboot_required is True
        assert odio.power.reboot_required_by == ["linux-image"]


async def test_power_updated_event(fake):
    async with pyodio.connect(fake.url) as odio:
        await eventually(lambda: odio.connected)
        assert odio.power.reboot_required is False
        assert odio.power.reboot_required_by == []
        log = []
        odio.power.on_change(lambda change, p: log.append((change, p.reboot_required, p.reboot_required_by)))

        fake.push(
            "power.updated",
            {
                "reboot": True,
                "power_off": True,
                "reboot_required": True,
                "reboot_required_by": ["linux-image", "libc6"],
            },
        )
        await eventually(lambda: odio.power.reboot_required)
        assert odio.power.can_power_off is True
        assert log == [("updated", True, ["linux-image", "libc6"])]

        fake.push(
            "power.updated", {"reboot": True, "power_off": True, "reboot_required": False, "reboot_required_by": []}
        )
        await eventually(lambda: not odio.power.reboot_required)
        assert odio.power.reboot_required_by == []


async def test_start_defers_sync_to_first_connect(fake):
    hub = OdioHub(fake.url)
    seen = []
    hub.on_connection_change(lambda c: seen.append((c, hub._server is not None)))
    await hub.start()
    await eventually(lambda: hub.connected)
    # Resync completed before the connection was reported.
    assert seen[0] == (True, True)
    assert hub.server.hostname == "odio-server"
    assert len(hub.players) == 1
    await hub.close()


async def test_start_survives_unreachable_server():
    hub = OdioHub("http://127.0.0.1:1")
    await hub.start()
    assert not hub.connected
    await hub.close()


async def test_backend_gating(fake):
    fake.server_info["backends"] = {
        "mpris": True,
        "pulseaudio": False,
        "systemd": False,
        "bluetooth": False,
        "power": False,
        "upgrade": False,
        "zeroconf": False,
    }
    async with pyodio.connect(fake.url) as odio:
        assert len(odio.players) == 1
        assert odio.audio.server is None
        assert len(odio.services) == 0
        assert odio.bluetooth.state is None
        assert odio.power.capabilities is None
        assert len(odio.input.devices) == 0
        assert odio.upgrade.status is None


async def test_resync_clears_backends_turned_off(fake):
    async with pyodio.connect(fake.url) as odio:
        player = odio.players.find("spotify")
        log = []
        for domain in (odio.players, odio.audio, odio.services, odio.bluetooth, odio.input, odio.power, odio.upgrade):
            domain.on_change(lambda change, obj: log.append((change, type(obj).__name__)))

        # The server restarts with every backend off.
        fake.server_info["backends"] = dict.fromkeys(fake.server_info["backends"], False)
        await odio._resync()

        assert len(odio.players) == 0 and not player.available
        assert odio.audio.server is None and odio.audio.kind == ""
        assert len(odio.audio.clients) == len(odio.audio.outputs) == 0
        assert len(odio.services) == 0
        assert odio.bluetooth.state is None and len(odio.bluetooth.devices) == 0
        assert len(odio.input.devices) == 0 and odio.input.bindings == []
        assert odio.power.capabilities is None and not odio.power.can_reboot
        assert odio.upgrade.status is None and not odio.upgrade.available
        assert ("removed", "Player") in log
        assert ("removed", "AudioClient") in log and ("removed", "AudioOutput") in log
        assert ("removed", "Service") in log
        assert ("removed", "BluetoothDevice") in log and ("updated", "Bluetooth") in log
        assert ("removed", "InputDevice") in log
        assert ("updated", "Power") in log and ("updated", "Upgrade") in log

        # Nothing left to drop: a further resync stays silent.
        log.clear()
        await odio._resync()
        assert log == []


async def test_resync_clears_services_when_none_configured(fake):
    async with pyodio.connect(fake.url) as odio:
        assert len(odio.services) == 1
        fake.services = None  # /services answers 404 once no unit is configured
        await odio._resync()
        assert len(odio.services) == 0


async def test_resync_survives_power_failure(fake):
    # A hung or failing /power is optional decoration; it must not abort the
    # resync and keep every consumer disconnected.
    hub = OdioHub(fake.url)

    async def _timeout():
        raise OdioTimeoutError("Timeout on GET /power")

    hub.client.get_power_capabilities = _timeout
    await hub.connect()
    await eventually(lambda: hub.connected)
    assert hub.power.capabilities is None
    assert hub.server.hostname == "odio-server"
    # /upgrade is fetched after /power: proves the resync ran past the failure.
    assert hub.upgrade.status is not None
    await hub.close()


async def test_hub_default_url_is_localhost():
    hub = OdioHub()
    assert hub.client.base_url == "http://localhost:8018"
    await hub.close()
