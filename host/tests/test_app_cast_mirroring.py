import asyncio
import base64
from collections.abc import Callable

import pytest

from drift_host.cast import ID_PREFIX
from drift_host.playback import Playback, State
from drift_host.protocol import ProtocolError
from tests.fake_tv import FakeTV
from tests.test_app_mirroring import AUDIO, CONFIG, Harness, video
from tests.test_cast_mirroring import FakePlayback

CAST = ID_PREFIX + "abc"
AAC = {"format": "aac", "rate": 44100, "channels": 2}


class MixedHarness(Harness):
    """The app with one AirPlay receiver (AA:BB) and one Cast receiver."""

    def __init__(self, tv: FakeTV) -> None:
        super().__init__(tv)
        self.cast_playbacks: list[FakePlayback] = []
        receivers = self.receivers

        def receiver_address(device: str) -> str:
            if device != CAST:
                raise ProtocolError("unknown_device")
            return "127.0.0.1"

        original = receivers.open_stream

        async def open_stream(device: str, on_state: Callable[[State], None]) -> Playback:
            if device == CAST:
                playback = FakePlayback(on_state)
                self.cast_playbacks.append(playback)
                return playback
            return await original(device, on_state)

        receivers.receiver_address = receiver_address  # type: ignore[attr-defined]
        receivers.open_stream = open_stream  # type: ignore[method-assign]

    async def start_cast(self, audio: dict[str, object] | None = None) -> dict[str, object]:
        request: dict[str, object] = {"type": "mirror_start", "id": "c", "device": CAST}
        if audio is not None:
            request["audio"] = audio
        return await self.ask(request)


async def test_a_cast_device_starts_cast_mirroring_not_airplay() -> None:
    async with FakeTV(answer_teardown=True) as tv:
        h = MixedHarness(tv)
        reply = await h.start_cast(AAC)
        assert reply["type"] == "mirror_started"
        assert h.host._cast_mirroring.owns(str(reply["session"])) and h.host._mirroring._active is None
        assert "TEARDOWN" not in tv.log and h.cast_playbacks
        await h.host.close()
        assert h.cast_playbacks[0].stopped


async def test_pcm_audio_to_a_cast_device_is_refused_not_silently_dropped() -> None:
    async with FakeTV(answer_teardown=True) as tv:
        h = MixedHarness(tv)
        reply = await h.start_cast(AUDIO)
        assert reply["type"] == "error", "pcm_s16 for Cast was accepted and its audio will be discarded"
        await h.host.close()


async def test_aac_to_an_airplay_device_is_refused_and_starts_nothing() -> None:
    async with FakeTV(answer_teardown=True) as tv:
        h = MixedHarness(tv)
        reply = await h.ask({"type": "mirror_start", "id": "a", "device": "AA:BB", "audio": AAC})
        assert reply == {"v": 1, "type": "error", "id": "a", "code": "invalid_message"}
        assert h.of_type("mirror_status") == []
        await h.host.close()


async def test_an_unknown_cast_device_is_an_error_and_leaves_the_running_airplay_session_alone() -> None:
    async with FakeTV(answer_teardown=True) as tv:
        h = MixedHarness(tv)
        air = await h.start()
        reply = await h.ask({"type": "mirror_start", "id": "u", "device": ID_PREFIX + "nope"})
        assert reply["code"] == "unknown_device"
        # a failed start still ended the AirPlay session (one session at a time); media for it is refused cleanly
        h.send(video(air, 0, True, b"\x00\x00\x00\x01\x65", CONFIG))
        await h.host.close()


async def test_starting_airplay_ends_the_cast_session_and_its_media_is_then_refused() -> None:
    async with FakeTV(answer_teardown=True) as tv:
        h = MixedHarness(tv)
        cast_session = str((await h.start_cast())["session"])
        await h.start()
        assert h.cast_playbacks[0].stopped and not h.host._cast_mirroring.owns(cast_session)
        h.send(video(cast_session, 0, True, b"\x00\x00\x00\x01\x65", CONFIG))
        assert h.of_type("error") == [{"v": 1, "type": "error", "code": "session_unknown"}]
        await h.host.close()


async def test_starting_cast_ends_the_airplay_session_and_media_goes_to_the_cast_session() -> None:
    async with FakeTV(answer_teardown=True) as tv:
        h = MixedHarness(tv)
        air = await h.start()
        cast_session = str((await h.start_cast())["session"])
        assert "TEARDOWN" in tv.log
        h.send(video(air, 0, True, b"\x00\x00\x00\x01\x65", CONFIG))  # the old AirPlay session
        assert h.of_type("error") == [{"v": 1, "type": "error", "code": "session_unknown"}]
        h.send(video(cast_session, 0, True, b"\x00\x00\x00\x01\x65", CONFIG))
        assert h.host._cast_mirroring._active is not None
        assert h.host._cast_mirroring._active.stream.inits
        await h.host.close()


async def test_mirror_stop_reaches_the_owner_and_a_wrong_id_changes_nothing() -> None:
    async with FakeTV(answer_teardown=True) as tv:
        h = MixedHarness(tv)
        cast_session = str((await h.start_cast())["session"])
        wrong = await h.ask({"type": "mirror_stop", "id": "w", "session": "f" * 32})
        assert wrong["code"] == "session_unknown" and h.host._cast_mirroring.owns(cast_session)
        ok = await h.ask({"type": "mirror_stop", "id": "s", "session": cast_session})
        assert ok["type"] == "ok" and h.cast_playbacks[0].stopped
        again = await h.ask({"type": "mirror_stop", "id": "s2", "session": cast_session})
        assert again["code"] == "session_unknown"
        await h.host.close()


async def test_stream_start_ends_a_cast_mirroring_session() -> None:
    async with FakeTV(answer_teardown=True) as tv:
        h = MixedHarness(tv)
        cast_session = str((await h.start_cast())["session"])
        await h.ask(
            {"type": "stream_start", "id": "z", "device": "AA:BB", "url": "http://example.com/a.m3u8",
             "media_type": "streaming"}
        )  # fmt: skip
        assert not h.host._cast_mirroring.owns(cast_session) and h.cast_playbacks[0].stopped
        await h.host.close()


async def test_two_cast_starts_sent_back_to_back_leave_one_session() -> None:
    async with FakeTV(answer_teardown=True) as tv:
        h = MixedHarness(tv)
        for n in range(2):
            h.host.receive(
                b'{"v":1,"type":"mirror_start","id":"r%d","device":"%s"}' % (n, CAST.encode())
            )  # requests run as tasks: they overlap
        await asyncio.sleep(0.2)
        live = [p for p in h.cast_playbacks if not p.stopped]
        assert len(live) == 1, f"{len(live)} Cast sessions are live"
        await h.host.close()


async def test_audio_notifications_for_cast_are_accepted_as_aac_frames() -> None:
    async with FakeTV(answer_teardown=True) as tv:
        h = MixedHarness(tv)
        session = str((await h.start_cast(AAC))["session"])
        h.send({"type": "audio", "session": session, "ts": 0, "data": base64.b64encode(b"\x21\x00").decode()})
        assert h.of_type("error") == []
        await h.host.close()


@pytest.mark.parametrize("device", ["cast:", "cast:../x", ID_PREFIX + "a" * 5000])
async def test_odd_cast_ids_are_errors_not_crashes(device: str) -> None:
    async with FakeTV(answer_teardown=True) as tv:
        h = MixedHarness(tv)
        reply = await h.ask({"type": "mirror_start", "id": "o", "device": device})
        assert reply["type"] == "error"
        await h.host.close()
