import asyncio
import io
import json
import threading
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pychromecast
import pytest
from pychromecast.models import CastInfo

from drift_host import messaging
from drift_host.airplay import Device
from drift_host.app import Host
from drift_host.cast import ID_PREFIX, CastPlayback, CastReceivers, state_of
from drift_host.playback import PlaybackError, State
from drift_host.protocol import ProtocolError
from drift_host.receivers import AllReceivers
from tests.fake_tv import eventually
from tests.test_app import FakeReceivers, frames

URL = "https://media.example/movie.mp4"
ID = f"{ID_PREFIX}5e6f"


class FakeMediaController:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[object, ...], dict[str, object]]] = []
        self.status: Any = None
        self.listener: Any = None
        self.fail = False

    def register_status_listener(self, listener: Any) -> None:
        self.listener = listener

    def play_media(self, *args: object, **kwargs: object) -> None:
        if self.fail:
            raise OSError("socket closed")
        self.calls.append(("play_media", args, kwargs))

    def pause(self, timeout: float = 10.0) -> None:
        self.calls.append(("pause", (), {}))

    def play(self, timeout: float = 10.0) -> None:
        self.calls.append(("play", (), {}))

    def seek(self, position: float, timeout: float = 10.0) -> None:
        self.calls.append(("seek", (position,), {}))


class FakeCast:
    def __init__(self) -> None:
        self.media_controller = FakeMediaController()
        self.log: list[str] = []

    wait_error: Exception | None = None

    def wait(self, timeout: float | None = None) -> None:
        self.log.append("wait")
        if self.wait_error is not None:
            raise self.wait_error

    def quit_app(self, timeout: float = 10.0) -> None:
        self.log.append("quit_app")

    def disconnect(self, timeout: float | None = None) -> None:
        self.log.append("disconnect")


def make(
    on_state: Callable[[State], None] | None = None,
) -> tuple[CastPlayback, FakeCast, list[Callable[[str], None]]]:
    cast = FakeCast()
    connections: list[Callable[[str], None]] = []

    def connect(device: str, on_connection: Callable[[str], None]) -> FakeCast:
        assert device == ID
        connections.append(on_connection)
        return cast

    return CastPlayback(connect, ID, on_state=on_state), cast, connections


def media_status(player_state: str, idle_reason: str | None = None, **fields: object) -> SimpleNamespace:
    return SimpleNamespace(player_state=player_state, idle_reason=idle_reason, **fields)


@pytest.mark.parametrize(
    ("player_state", "idle_reason", "expected"),
    [
        ("PLAYING", None, "playing"),
        ("PAUSED", None, "paused"),
        ("BUFFERING", None, "loading"),
        ("IDLE", "FINISHED", "ended"),
        ("IDLE", "ERROR", "failed"),
        ("IDLE", "CANCELLED", None),
        ("IDLE", None, None),
        ("UNKNOWN", None, None),
    ],
)
def test_cast_player_states_map_to_drift_states(
    player_state: str, idle_reason: str | None, expected: State | None
) -> None:
    assert state_of(player_state, idle_reason) == expected


async def test_load_plays_an_mp4_from_the_start_position() -> None:
    playback, cast, _ = make()
    await playback.start()
    await playback.load(URL, "file", 30.0)
    [(name, args, kwargs)] = cast.media_controller.calls
    assert (name, args) == ("play_media", (URL, "video/mp4"))
    assert kwargs == {"current_time": 30.0, "autoplay": True, "stream_type": "BUFFERED"}


async def test_load_tells_the_receiver_an_hls_address_is_hls() -> None:
    playback, cast, _ = make()
    await playback.start()
    await playback.load("https://media.example/a.m3u8", "streaming")
    assert cast.media_controller.calls[0][1][1] == "application/x-mpegURL"


async def test_pause_resume_and_seek_go_to_the_receiver() -> None:
    playback, cast, _ = make()
    await playback.start()
    await playback.pause()
    await playback.resume()
    assert await playback.seek(12.5) == 12.5
    assert [c[0] for c in cast.media_controller.calls] == ["pause", "play", "seek"]
    assert cast.media_controller.calls[2][1] == (12.5,)


async def test_a_receiver_that_drops_the_connection_while_loading_is_a_playback_error() -> None:
    playback, cast, _ = make()
    await playback.start()
    cast.media_controller.fail = True
    with pytest.raises(PlaybackError):
        await playback.load(URL, "file")


async def test_the_receivers_notifications_become_states_even_from_another_thread() -> None:
    states: list[State] = []
    playback, cast, _ = make(states.append)
    await playback.start()
    thread = threading.Thread(target=lambda: cast.media_controller.listener.new_media_status(media_status("PLAYING")))
    thread.start()
    await eventually(lambda: states == ["playing"])
    cast.media_controller.listener.load_media_failed(1, 2)
    await eventually(lambda: states == ["playing", "failed"])
    thread.join()


async def test_info_reports_position_duration_and_state() -> None:
    playback, cast, _ = make()
    await playback.start()
    assert (await playback.info()).state is None  # nothing reported yet
    cast.media_controller.status = media_status("PAUSED", current_time=42.0, adjusted_current_time=99.0, duration=300.0)
    info = await playback.info()
    assert (info.state, info.position, info.duration, info.rate) == ("paused", 42.0, 300.0, 0.0)
    cast.media_controller.status = media_status("PLAYING", current_time=42.0, adjusted_current_time=43.0, duration=None)
    info = await playback.info()
    assert (info.state, info.position, info.duration, info.rate) == ("playing", 43.0, None, 1.0)


async def test_losing_the_connection_ends_the_session() -> None:
    playback, _, connections = make()
    await playback.start()
    connections[0]("CONNECTING")  # pychromecast announces each (re)connect attempt: not the end
    connections[0]("CONNECTED")
    connections[0]("FAILED")
    await asyncio.sleep(0.05)
    assert not playback.ended.is_set()
    connections[0]("LOST")
    await asyncio.wait_for(playback.ended.wait(), 1)


async def test_a_receiver_that_never_answers_is_a_playback_error_and_the_connection_is_closed() -> None:
    from pychromecast.error import RequestTimeout

    playback, cast, _ = make()
    cast.wait_error = RequestTimeout("wait", 8.0)
    with pytest.raises(PlaybackError):
        await playback.start()
    assert cast.log == ["wait", "quit_app", "disconnect"]  # pychromecast's thread would otherwise retry for ever
    assert playback.ended.is_set()


async def test_a_cast_library_error_on_a_command_is_a_playback_error() -> None:
    from pychromecast.error import NotConnected

    playback, cast, _ = make()
    await playback.start()

    def refuse(*args: object, **kwargs: object) -> None:
        raise NotConnected

    cast.media_controller.pause = refuse  # type: ignore[method-assign]
    with pytest.raises(PlaybackError):
        await playback.pause()


async def test_stop_leaves_the_receiver_once() -> None:
    playback, cast, _ = make()
    await playback.start()
    await playback.stop()
    await playback.stop()
    assert cast.log == ["wait", "quit_app", "disconnect"]
    assert playback.ended.is_set()


async def test_replay_plays_the_same_address_again() -> None:
    playback, cast, _ = make()
    await playback.start()
    with pytest.raises(PlaybackError):
        await playback.replay()  # nothing loaded yet
    await playback.load(URL, "file")
    await playback.replay(5.0)
    assert [c[1][0] for c in cast.media_controller.calls] == [URL, URL]
    assert cast.media_controller.calls[1][2]["current_time"] == 5.0


def test_a_cast_receiver_the_last_scan_did_not_find_is_unknown() -> None:
    with pytest.raises(ProtocolError) as e:
        CastReceivers().open_stream(ID, lambda state: None)
    assert e.value.code == "unknown_device"


class _Cast:
    """Stands in for CastReceivers."""

    def __init__(self, devices: list[Device] | None = None, error: Exception | None = None) -> None:
        self.devices, self.error = devices or [], error
        self.cast = FakeCast()

    async def scan(self, listen: float) -> list[Device]:
        if self.error is not None:
            raise self.error
        return self.devices

    def open_stream(self, device: str, on_state: Callable[[State], None]) -> CastPlayback:
        return CastPlayback(lambda device, on_connection: self.cast, device, on_state=on_state)

    async def close(self) -> None:
        pass


def both(cast: _Cast) -> AllReceivers:
    return AllReceivers(FakeReceivers(), cast)  # type: ignore[arg-type]


async def test_a_scan_lists_airplay_and_cast_receivers_together() -> None:
    tv = Device(ID, "Bedroom TV", "Google TV Streamer", mirror=False, paired=True)
    devices = await both(_Cast([tv])).scan(1)
    assert [d.id for d in devices] == ["AA:BB", ID]


async def test_a_failing_cast_scan_does_not_hide_airplay_receivers() -> None:
    devices = await both(_Cast(error=OSError("no multicast"))).scan(1)
    assert [d.id for d in devices] == ["AA:BB"]


async def test_cast_receivers_need_no_pairing_and_cannot_mirror() -> None:
    receivers = both(_Cast())
    await receivers.pair(ID, lambda: asyncio.sleep(0, "0000"))  # no PIN asked, nothing raised
    with pytest.raises(ProtocolError) as e:
        await receivers.open_mirror(ID)
    assert e.value.code == "mirror_unsupported"


async def test_stream_start_on_a_cast_receiver_plays_the_url_and_reports_its_state() -> None:
    cast = _Cast([Device(ID, "Bedroom TV", "Chromecast", mirror=False, paired=True)])
    stdout = io.BytesIO()
    host = Host(both(cast), messaging.Writer(stdout))

    async def ask(request: dict[str, object]) -> dict[str, Any]:
        await host.handle(json.dumps({"v": 1, **request}).encode())
        return [m for m in frames(stdout.getvalue()) if isinstance(m, dict) and m.get("id") == request["id"]][-1]

    reply = await ask({"type": "stream_start", "id": "s", "device": ID, "url": URL, "media_type": "file"})
    assert reply["type"] == "stream_started"
    session = reply["session"]
    assert cast.cast.media_controller.calls[0][1] == (URL, "video/mp4")
    cast.cast.media_controller.listener.new_media_status(media_status("PLAYING"))
    await eventually(
        lambda: (
            ("stream_status", session, "playing")
            in [(m["type"], m.get("session"), m.get("state")) for m in frames(stdout.getvalue()) if isinstance(m, dict)]
        )
    )
    assert (await ask({"type": "stream_control", "id": "p", "session": session, "action": "pause"}))["type"] == "ok"
    assert cast.cast.media_controller.calls[-1][0] == "pause"
    assert (await ask({"type": "stream_stop", "id": "x", "session": session}))["type"] == "ok"
    assert cast.cast.log[-2:] == ["quit_app", "disconnect"]
    await host.close()


def _info(uuid: int, model: str, cast_type: str | None) -> CastInfo:
    return CastInfo(set(), UUID(int=uuid), model, model, "192.0.2.1", 8009, cast_type, None)


class _Discovery:
    """pychromecast's discovery and type lookup, with no network."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, infos: list[CastInfo], types: dict[str, str]) -> None:
        self.responders: list[_Responder] = []
        self.asked: list[str] = []

        def create() -> _Responder:
            self.responders.append(_Responder())
            return self.responders[-1]

        def discover(timeout: float, zeroconf_instance: _Responder) -> tuple[list[CastInfo], Any]:
            assert not zeroconf_instance.closed
            return infos, SimpleNamespace(stop_discovery=zeroconf_instance.close)

        def cast_type(info: CastInfo, zc: _Responder, timeout: float) -> CastInfo:
            assert info.model_name is not None
            assert not zc.closed
            self.asked.append(info.model_name)
            return _info(info.uuid.int, info.model_name, types[info.model_name])

        monkeypatch.setattr(pychromecast.discovery, "create_zeroconf", create)
        monkeypatch.setattr(pychromecast.discovery, "discover_chromecasts", discover)
        monkeypatch.setattr(pychromecast.dial, "get_cast_type", cast_type)


class _Responder:
    closed = False

    def close(self) -> None:
        self.closed = True


async def test_a_tv_of_an_unlisted_model_is_asked_what_it_is_and_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    infos = [_info(1, "KIVI", None), _info(2, "Soundbar", None), _info(3, "Chromecast", "cast")]
    discovery = _Discovery(monkeypatch, infos, {"KIVI": "cast", "Soundbar": "audio"})
    devices = await CastReceivers().scan(1)
    assert [d.model for d in devices] == ["KIVI", "Chromecast"]
    assert sorted(discovery.asked) == ["KIVI", "Soundbar"]


async def test_each_scan_uses_its_own_responder_and_leaves_the_shared_one_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    discovery = _Discovery(monkeypatch, [_info(3, "Chromecast", "cast")], {})
    receivers = CastReceivers()
    shared = receivers._zeroconf = _Responder()  # what connecting uses
    await receivers.scan(1)
    assert len(await receivers.scan(1)) == 1
    assert [r.closed for r in discovery.responders] == [True, True]
    assert not shared.closed


async def test_a_receiver_that_gives_an_odd_answer_is_still_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    _Discovery(monkeypatch, [_info(1, "KIVI", None)], {})  # no type for it: the lookup raises
    assert [d.model for d in await CastReceivers().scan(1)] == ["KIVI"]
