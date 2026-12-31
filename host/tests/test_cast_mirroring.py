import asyncio
import base64
import io
import re
from collections.abc import AsyncIterator, Callable

import av
import pytest

from drift_host import cast_mirroring
from drift_host.cast_mirroring import CastMirroring, Segmenter
from drift_host.mirror import fmp4
from drift_host.mirror.packets import VideoConfig
from drift_host.playback import Playback, PlaybackError, PlaybackInfo, State
from drift_host.protocol import ProtocolError
from tests.fake_tv import eventually
from tests.test_fmp4 import aac_frames, make_clip, video_samples
from tests.test_relay import fetch, get

DEVICE = "cast:abc"


@pytest.fixture(scope="module")
def clip(tmp_path_factory: pytest.TempPathFactory) -> tuple[VideoConfig, list[fmp4.VideoSample]]:
    path = tmp_path_factory.mktemp("clip") / "clip.mp4"
    make_clip(path, frames=300, fps=30)  # 10 s, a keyframe every half second
    return video_samples(path)


class FakePlayback:
    def __init__(self, on_state: Callable[[State], None]) -> None:
        self.on_state = on_state
        self.ended = asyncio.Event()
        self.loaded: tuple[str, str, bool] | None = None
        self.stopped = False
        self.fail_start = False
        self.auto_play = True

    async def start(self) -> None:
        if self.fail_start:
            raise PlaybackError("connect failed")

    async def load(self, url: str, media_type: str, position: float = 0.0, *, live: bool = False) -> None:
        self.loaded = (url, media_type, live)
        if self.auto_play:
            self.on_state("playing")

    async def replay(self, position: float = 0.0) -> None: ...
    async def pause(self) -> None: ...
    async def resume(self) -> None: ...
    async def seek(self, position: float) -> None: ...
    async def info(self) -> PlaybackInfo:
        return PlaybackInfo("playing", 1.0, 0.0, None, None)

    async def stop(self) -> None:
        self.stopped = True
        self.ended.set()


class FakeSource:
    def __init__(self) -> None:
        self.playback: FakePlayback | None = None
        self.fail_start = False

    def receiver_address(self, device: str) -> str:
        if device != DEVICE:
            raise ProtocolError("unknown_device")
        return "127.0.0.1"

    async def open_stream(self, device: str, on_state: Callable[[State], None]) -> Playback:
        playback = FakePlayback(on_state)
        playback.fail_start = self.fail_start
        self.playback = playback
        return playback


def feed(
    mirroring: CastMirroring,
    session: str,
    config: VideoConfig,
    samples: list[fmp4.VideoSample],
    audio: list[bytes] | None = None,
) -> None:
    """The extension's notifications for a clip: video at its own pace, AAC frames alongside."""
    ts = 0
    frames = iter(audio or [])
    audio_ts = 0
    for i, s in enumerate(samples):
        message: dict[str, object] = {
            "type": "video", "session": session, "ts": ts, "key": s.keyframe,
            "data": base64.b64encode(s.data).decode(),
        }  # fmt: skip
        if i == 0:
            message["config"] = {
                "codec": config.codec, "record": base64.b64encode(config.record).decode(),
                "width": config.width, "height": config.height,
            }  # fmt: skip
        mirroring.media(message)
        ts += round(s.duration * 1_000_000 / fmp4.VIDEO_TIMESCALE)
        while audio_ts <= ts:
            frame = next(frames, None)
            if frame is None:
                break
            mirroring.media(
                {"type": "audio", "session": session, "ts": audio_ts, "data": base64.b64encode(frame).decode()}
            )
            audio_ts += 1024 * 1_000_000 // 44100


@pytest.fixture
def events() -> list[dict[str, object]]:
    return []


@pytest.fixture
async def mirroring(events: list[dict[str, object]]) -> AsyncIterator[CastMirroring]:
    m = CastMirroring(FakeSource(), events.append)
    yield m
    await m.close()


def source(m: CastMirroring) -> FakeSource:
    return m._receivers  # type: ignore[return-value]


async def test_a_started_session_serves_a_stream_the_receiver_can_play(
    mirroring: CastMirroring, clip: tuple[VideoConfig, list[fmp4.VideoSample]], events: list[dict[str, object]]
) -> None:
    config, samples = clip
    _, aac = aac_frames(seconds=6)
    session = await mirroring.start(DEVICE, audio=True)
    assert events[-1] == {"type": "mirror_status", "session": session, "state": "mirroring", "dropped": 0}
    feed(mirroring, session, config, samples, aac)
    playback = source(mirroring).playback
    assert playback is not None
    await eventually(lambda: playback.loaded is not None)
    url, media_type, live = playback.loaded  # type: ignore[misc]
    assert (media_type, live) == ("streaming", True)
    base = re.match(r"http://127\.0\.0\.1:(\d+)(/.+/)live\.m3u8", url)
    assert base is not None
    port, prefix = int(base.group(1)), base.group(2)
    playlist = (await fetch(port, get(prefix + "live.m3u8")))[2].decode()
    names = re.findall(r"^seg-\d+\.m4s$", playlist, re.M)
    assert len(names) >= 2 and "init-0.mp4" in playlist
    init = (await fetch(port, get(prefix + "init-0.mp4")))[2]
    pieces = [(await fetch(port, get(prefix + n)))[2] for n in names]
    with av.open(io.BytesIO(init + b"".join(pieces)), "r") as container:
        assert container.streams.video[0].codec_context.name == "h264"
        assert container.streams.audio[0].codec_context.name == "aac"
    with av.open(io.BytesIO(init + b"".join(pieces)), "r") as container:
        assert len(list(container.decode(video=0))) >= 30
    with av.open(io.BytesIO(init + b"".join(pieces)), "r") as container:
        assert len(list(container.decode(audio=0))) > 20


async def test_the_receiver_is_not_told_to_play_before_segments_exist(mirroring: CastMirroring) -> None:
    await mirroring.start(DEVICE, audio=False)
    await asyncio.sleep(0.3)
    assert source(mirroring).playback is not None and source(mirroring).playback.loaded is None  # type: ignore[union-attr]


async def test_stopping_stops_the_receiver_and_closes_the_relay(
    mirroring: CastMirroring, events: list[dict[str, object]]
) -> None:
    session = await mirroring.start(DEVICE, audio=False)
    relay = mirroring._active.relay  # type: ignore[union-attr]
    port = relay.port
    await mirroring.stop(session)
    assert source(mirroring).playback.stopped  # type: ignore[union-attr]
    assert events[-1]["state"] == "stopped" and "reason" not in events[-1]
    with pytest.raises(OSError):
        await asyncio.open_connection("127.0.0.1", port)
    with pytest.raises(ProtocolError):
        await mirroring.stop(session)


async def test_a_second_start_replaces_the_first(mirroring: CastMirroring, events: list[dict[str, object]]) -> None:
    first = await mirroring.start(DEVICE, audio=False)
    second = await mirroring.start(DEVICE, audio=False)
    assert first != second
    assert not mirroring.owns(first) and mirroring.owns(second)
    assert any(e["session"] == first and e["state"] == "stopped" for e in events)


async def test_a_receiver_that_cannot_be_reached_fails_the_start(mirroring: CastMirroring) -> None:
    source(mirroring).fail_start = True
    with pytest.raises(ProtocolError) as e:
        await mirroring.start(DEVICE, audio=False)
    assert e.value.code == "mirror_failed"
    assert not mirroring.owns("x") and mirroring._active is None


async def test_a_receiver_that_fails_while_mirroring_ends_the_session(
    mirroring: CastMirroring, events: list[dict[str, object]]
) -> None:
    await mirroring.start(DEVICE, audio=False)
    source(mirroring).playback.on_state("failed")  # type: ignore[union-attr]
    await eventually(lambda: events[-1]["state"] == "stopped")
    assert events[-1]["reason"] == "mirror_failed"


async def test_no_video_for_a_long_time_ends_the_session(
    mirroring: CastMirroring, events: list[dict[str, object]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cast_mirroring, "GO_LIVE_TIMEOUT", 0.1)
    await mirroring.start(DEVICE, audio=False)
    await eventually(lambda: events[-1]["state"] == "stopped")
    assert events[-1]["reason"] == "mirror_failed"


async def test_a_receiver_that_never_plays_ends_the_session(
    mirroring: CastMirroring,
    clip: tuple[VideoConfig, list[fmp4.VideoSample]],
    events: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cast_mirroring, "PLAY_TIMEOUT", 0.1)
    session = await mirroring.start(DEVICE, audio=False)
    playback = source(mirroring).playback
    assert playback is not None
    playback.auto_play = False
    feed(mirroring, session, *clip)
    await eventually(lambda: events[-1]["state"] == "stopped")
    assert events[-1]["reason"] == "mirror_failed"


async def test_media_for_another_session_is_refused(mirroring: CastMirroring) -> None:
    await mirroring.start(DEVICE, audio=False)
    with pytest.raises(ProtocolError):
        mirroring.media({"type": "audio", "session": "nope", "ts": 0, "data": "AAAA"})


async def test_undecodable_media_is_dropped_not_fatal(
    mirroring: CastMirroring, events: list[dict[str, object]]
) -> None:
    session = await mirroring.start(DEVICE, audio=False)
    mirroring.media({"type": "video", "session": session, "ts": 0, "key": True, "data": "!!!!"})
    assert mirroring.owns(session)
    assert mirroring._active.dropped == 1  # type: ignore[union-attr]


async def test_an_unknown_device_is_refused(mirroring: CastMirroring) -> None:
    with pytest.raises(ProtocolError) as e:
        await mirroring.start("cast:other", audio=False)
    assert e.value.code == "unknown_device"


def test_a_resolution_change_starts_a_new_init_segment(clip: tuple[VideoConfig, list[fmp4.VideoSample]]) -> None:
    config, samples = clip
    seg = Segmenter(audio=False)
    inits, _ = seg.video(samples[0].data, 0, True, config)
    assert [e for e, _ in inits] == [0]
    other = VideoConfig(config.codec, config.record, 640, 480)
    inits, _ = seg.video(samples[0].data, 33_333, True, other)
    assert [e for e, _ in inits] == [1]
    assert seg.epoch == 1


def test_segments_start_on_keyframes_and_are_about_two_seconds(
    clip: tuple[VideoConfig, list[fmp4.VideoSample]],
) -> None:
    config, samples = clip
    seg = Segmenter(audio=False)
    ts, done = 0, []
    for i, s in enumerate(samples):
        _, finished = seg.video(s.data, ts, s.keyframe, config if i == 0 else None)
        done += finished
        ts += 33_333
    assert len(done) == 3 and all(2.0 <= d.duration < 2.6 for d in done)
    assert [d.sequence for d in done] == [0, 1, 2]


def test_delta_frames_before_the_first_keyframe_are_ignored(clip: tuple[VideoConfig, list[fmp4.VideoSample]]) -> None:
    config, samples = clip
    seg = Segmenter(audio=False)
    seg.video(samples[1].data, 0, False, config)
    assert seg._pending is None and not seg._segment


def test_sound_captured_while_the_video_encoder_warmed_up_is_kept(
    clip: tuple[VideoConfig, list[fmp4.VideoSample]],
) -> None:
    config, samples = clip
    seg = Segmenter(audio=True)
    for ts in (0, 500_000, 1_000_000):  # µs; the picture starts at 500 ms but arrives after all three
        seg.audio_frame(b"frame", ts)
    seg.video(samples[0].data, 500_000, True, config)
    # The frame from before the picture is left out; the others sit where they were captured.
    assert [start for start, _ in seg._frames] == [0, 1024]
    assert seg._audio_base == 0
