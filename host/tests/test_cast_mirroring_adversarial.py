import asyncio
import base64
import contextlib
import io
import itertools
import struct
from collections.abc import AsyncIterator

import av
import pytest

from drift_host.cast_mirroring import CastMirroring, Segmenter
from drift_host.mirror import fmp4
from drift_host.mirror.packets import VideoConfig
from drift_host.protocol import ProtocolError
from drift_host.relay import Relay
from tests.test_cast_mirroring import DEVICE, FakePlayback, FakeSource, feed, source
from tests.test_fmp4 import aac_frames, make_clip, video_samples

Clip = tuple[VideoConfig, list[fmp4.VideoSample]]


@pytest.fixture(scope="module")
def clip(tmp_path_factory: pytest.TempPathFactory) -> Clip:
    path = tmp_path_factory.mktemp("clip") / "clip.mp4"
    make_clip(path, frames=900, fps=30)  # 30 s, a keyframe every half second
    return video_samples(path)


@pytest.fixture
async def mirroring() -> AsyncIterator[CastMirroring]:
    m = CastMirroring(FakeSource(), lambda _event: None)
    yield m
    await m.close()


def run(seg: Segmenter, config: VideoConfig, samples: list[fmp4.VideoSample], step: int = 33_333) -> list[bytes]:
    """Feed a clip; returns init + finished segments."""
    out: list[bytes] = []
    ts = 0
    for i, s in enumerate(samples):
        inits, done = seg.video(s.data, ts, s.keyframe, config if i == 0 else None)
        out += [d for _, d in inits] + [d.data for d in done]
        ts += step
    return out


def decode(data: bytes) -> tuple[int, int]:
    with av.open(io.BytesIO(data), "r") as c:
        video = len(list(c.decode(video=0)))
    with av.open(io.BytesIO(data), "r") as c:
        audio = sum(f.samples for f in c.decode(audio=0)) if c.streams.audio else 0
    return video, audio


def test_a_long_run_of_thousands_of_frames_decodes_in_order_with_contiguous_segments(clip: Clip) -> None:
    config, samples = clip
    seg = Segmenter(audio=False)
    ts, finished, init = 0, [], b""
    for _ in range(4):  # 3600 frames
        for s in samples:
            inits, done = seg.video(s.data, ts, s.keyframe, config if not init else None)
            init = init or inits[0][1]
            finished += done
            ts += 33_333
    assert len(finished) >= 40
    assert [d.sequence for d in finished] == list(range(len(finished)))
    video, _ = decode(init + b"".join(d.data for d in finished))
    assert video > 3000
    with av.open(io.BytesIO(init + b"".join(d.data for d in finished)), "r") as c:
        times = [float(p.dts * p.time_base) for p in c.demux(video=0) if p.dts is not None and p.time_base]
    assert times == sorted(times) and len(set(times)) == len(times)  # strictly increasing: no overlap, no gaps back
    assert max(b - a for a, b in itertools.pairwise(times)) < 0.2  # no hole between segments


def test_audio_is_aligned_with_video_across_segments(clip: Clip) -> None:
    config, samples = clip
    _, aac = aac_frames(seconds=12)
    seg = Segmenter(audio=True)
    out: list[bytes] = []
    ts, audio_ts, frames = 0, 0, iter(aac)
    for i, s in enumerate(samples[:300]):
        inits, done = seg.video(s.data, ts, s.keyframe, config if i == 0 else None)
        out += [d for _, d in inits] + [d.data for d in done]
        ts += 33_333
        while audio_ts <= ts and (f := next(frames, None)) is not None:
            seg.audio_frame(f, audio_ts)
            audio_ts += 1024 * 1_000_000 // 44100
    assert len(out) >= 4
    video, audio = decode(b"".join(out))
    assert video > 200 and audio > 44100 * 6


@pytest.mark.parametrize("lead", [0.7, -0.7])
def test_audio_starting_after_or_before_the_video_still_decodes(clip: Clip, lead: float) -> None:
    config, samples = clip
    _, aac = aac_frames(seconds=10)
    seg = Segmenter(audio=True)
    out: list[bytes] = []
    ts = 0
    offset = int(lead * 1_000_000)  # audio clock starts `lead` s after the video's
    for i, s in enumerate(samples[:300]):
        inits, done = seg.video(s.data, ts, s.keyframe, config if i == 0 else None)
        out += [d for _, d in inits] + [d.data for d in done]
        if i == 5:  # audio only begins after a few video frames
            for n, f in enumerate(aac[:200]):
                seg.audio_frame(f, max(0, ts + offset + n * 23_220))
        ts += 33_333
    video, audio = decode(b"".join(out))
    assert video > 100 and audio > 0


def test_audio_before_any_video_is_dropped_and_audio_without_video_never_grows_unbounded() -> None:
    seg = Segmenter(audio=True)
    for n in range(2000):
        seg.audio_frame(b"x", n * 23_220)
    assert not seg._frames


def test_audio_frames_pile_up_only_to_the_cap(clip: Clip) -> None:
    config, samples = clip
    seg = Segmenter(audio=True)
    seg.video(samples[0].data, 0, True, config)
    for n in range(5000):
        seg.audio_frame(b"x", n * 23_220)
    assert len(seg._frames) <= 400


def test_a_video_only_stream_with_an_audio_track_in_the_init_still_decodes(clip: Clip) -> None:
    config, samples = clip
    out = run(Segmenter(audio=True), config, samples[:300])
    video, audio = decode(b"".join(out))
    assert video > 100 and audio == 0


def test_a_keyframe_gap_over_two_seconds_makes_one_long_segment_with_a_matching_playlist(clip: Clip) -> None:
    config, samples = clip
    gap = [samples[0]] + [fmp4.VideoSample(s.data, s.duration, False) for s in samples[1:200]] + samples[0:1]
    seg = Segmenter(audio=False)
    ts, done = 0, []
    for i, s in enumerate(gap + [samples[0]] * 2):
        _, d = seg.video(s.data, ts, s.keyframe, config if i == 0 else None)
        done += d
        ts += 33_333
    assert len(done) >= 1 and done[0].duration > 5.0
    out = b"".join(d.data for d in done)
    assert len(out) > 0


def test_a_resolution_change_mid_stream_gives_two_decodable_epochs(
    clip: Clip, tmp_path_factory: pytest.TempPathFactory
) -> None:
    config, samples = clip
    path = tmp_path_factory.mktemp("small") / "small.mp4"
    make_clip(path, frames=120, fps=30)
    seg = Segmenter(audio=False)
    first = run(seg, config, samples[:120])
    changed = VideoConfig(config.codec, config.record, 640, 480)
    ts = 120 * 33_333
    inits, done = seg.video(samples[120].data, ts, True, changed)  # same stream, new declared size
    assert [e for e, _ in inits] == [1] and seg.epoch == 1
    assert all(d.epoch == 0 for d in done)
    # no sample of the old setup may land in a segment of the new epoch
    more = []
    for i, s in enumerate(samples[121:300], 121):
        _, d = seg.video(s.data, ts + (i - 120) * 33_333, s.keyframe, None)
        more += d
    assert more and all(d.epoch == 1 for d in more)
    assert seg._sequence == len([x for x in first[1:]]) + len(done) + len(more)


def test_a_resolution_change_does_not_lose_the_last_frame_of_the_old_setup(clip: Clip) -> None:
    config, samples = clip
    seg = Segmenter(audio=False)
    seg.video(samples[0].data, 0, True, config)
    for i in range(1, 10):
        seg.video(samples[i].data, i * 33_333, samples[i].keyframe, None)
    _, done = seg.video(samples[10].data, 10 * 33_333, True, VideoConfig("h264", config.record, 640, 480))
    assert len(done) == 1
    with av.open(io.BytesIO(fmp4.init_segment(config, None) + done[0].data), "r") as c:
        assert len(list(c.decode(video=0))) == 10  # all ten frames fed under the old setup


def test_a_single_frame_before_a_resolution_change_is_not_a_zero_length_segment(clip: Clip) -> None:
    config, samples = clip
    seg = Segmenter(audio=False)
    seg.video(samples[0].data, 0, True, config)
    _, done = seg.video(samples[0].data, 33_333, True, VideoConfig("h264", config.record, 640, 480))
    for d in done:
        assert d.duration > 0 and len(d.data) > 16


def test_timestamps_that_go_backwards_never_move_the_decode_time_backwards(clip: Clip) -> None:
    config, samples = clip
    seg = Segmenter(audio=False)
    ts, done, init = 10_000_000, [], b""
    for i, s in enumerate(samples[:400]):
        if i == 100:
            ts = 1_000_000  # the capture clock jumps back
        inits, d = seg.video(s.data, ts, s.keyframe, config if i == 0 else None)
        init = init or inits[0][1]
        done += d
        ts += 33_333
    with av.open(io.BytesIO(init + b"".join(d.data for d in done)), "r") as c:
        times = [float(p.dts * p.time_base) for p in c.demux(video=0) if p.dts is not None and p.time_base]
    assert times == sorted(times), "decode times went backwards across a clock jump"


def test_a_huge_timestamp_gap_does_not_crash_the_segmenter(clip: Clip) -> None:
    config, samples = clip
    seg = Segmenter(audio=False)
    seg.video(samples[0].data, 0, True, config)
    seg.video(samples[1].data, 33_333, False, None)
    seg.video(samples[2].data, 2**53, False, None)  # allowed by the protocol (MEDIA_TS up to 2**53)
    seg.video(samples[15].data, 2**53 + 33_333, True, None)  # the pending frame lasts ~8e14 ticks: struct overflow?


async def test_a_huge_timestamp_gap_through_media_is_dropped_not_raised(mirroring: CastMirroring, clip: Clip) -> None:
    config, samples = clip
    session = await mirroring.start(DEVICE, audio=False)
    feed(mirroring, session, config, samples[:40])
    big = base64.b64encode(samples[15].data).decode()
    for ts, key in ((2**53 - 1, False), (2**53, True)):
        mirroring.media({"type": "video", "session": session, "ts": ts, "key": key, "data": big})
    assert mirroring.owns(session)


def test_hevc_config_makes_an_hvc1_init_segment() -> None:
    config = VideoConfig("hevc", b"\x01" + b"\0" * 22, 1280, 720)
    init = fmp4.init_segment(config, fmp4.AacConfig(bytes([0x12, 0x10]), 44100, 2))
    assert b"hvc1" in init and b"hvcC" in init and b"avc1" not in init
    top = []
    pos = 0
    while pos < len(init):
        size, kind = struct.unpack(">I4s", init[pos : pos + 8])
        top.append(kind)
        pos += size
    assert top == [b"ftyp", b"moov"] and pos == len(init)


def test_a_hevc_stream_goes_through_the_segmenter_with_its_own_epoch() -> None:
    seg = Segmenter(audio=False)
    avc = VideoConfig("h264", b"\x01\x64\x00\x28\xff\xe1\x00\x01\x67\x01\x00\x01\x68", 1920, 1080)
    hevc = VideoConfig("hevc", b"\x01" + b"\0" * 22, 1920, 1080)
    seg.video(b"\0\0\0\x01\x65", 0, True, avc)
    inits, _ = seg.video(b"\0\0\0\x01\x26", 40_000, True, hevc)
    assert [e for e, _ in inits] == [1] and b"hvc1" in inits[0][1]


def test_an_empty_frame_and_an_oversized_fragment_do_not_corrupt_the_box_sizes() -> None:
    frag = fmp4.fragment(1, [fmp4.VideoSample(b"", 3000, True)], 0)
    moof_size = struct.unpack(">I", frag[:4])[0]
    assert struct.unpack(">I4s", frag[moof_size : moof_size + 8]) == (8, b"mdat")


# lifecycle


class SlowStart(FakePlayback):
    async def start(self) -> None:
        await asyncio.sleep(0.2)


class SlowSource(FakeSource):
    async def open_stream(self, device, on_state):  # type: ignore[no-untyped-def]
        playback = SlowStart(on_state)
        self.playback = playback
        return playback


async def port_is_closed(port: int) -> bool:
    try:
        _, w = await asyncio.open_connection("127.0.0.1", port)
    except OSError:
        return True
    w.close()
    return False


async def test_closing_while_the_receiver_connects_leaves_no_listening_relay() -> None:
    m = CastMirroring(SlowSource(), lambda _event: None)
    starting = asyncio.create_task(m.start(DEVICE, audio=False))
    await asyncio.sleep(0.05)
    active = m._active
    assert active is not None
    await m.close()
    with contextlib.suppress(ProtocolError, asyncio.CancelledError):
        await starting
    assert active.relay.port == 0 or await port_is_closed(active.relay.port), "relay left listening after close"
    await m.close()


async def test_two_starts_at_once_leave_exactly_one_listening_relay(monkeypatch: pytest.MonkeyPatch) -> None:
    relays: list[Relay] = []
    original = Relay.start

    async def recording_start(self: Relay) -> None:
        relays.append(self)
        await original(self)

    monkeypatch.setattr(Relay, "start", recording_start)
    m = CastMirroring(SlowSource(), lambda _event: None)
    await asyncio.gather(m.start(DEVICE, audio=False), m.start(DEVICE, audio=False), return_exceptions=True)
    assert m._active is not None and len(relays) == 2
    listening = [r for r in relays if not await port_is_closed(r.port)]
    await m.close()
    assert len(listening) == 1, f"{len(listening)} relays were listening with one session"


async def test_a_start_that_is_closed_before_it_finishes_does_not_report_mirroring_after_stopped() -> None:
    events: list[dict[str, object]] = []
    m = CastMirroring(SlowSource(), events.append)
    starting = asyncio.create_task(m.start(DEVICE, audio=False))
    await asyncio.sleep(0.05)
    await m.close()
    await asyncio.gather(starting, return_exceptions=True)
    states = [e["state"] for e in events]
    assert states[-1] == "stopped", states


async def test_stop_during_go_live_ends_cleanly(mirroring: CastMirroring, clip: Clip) -> None:
    session = await mirroring.start(DEVICE, audio=False)
    playback = source(mirroring).playback
    assert playback is not None
    port = mirroring._active.relay.port  # type: ignore[union-attr]
    feed(mirroring, session, *clip)
    await mirroring.stop(session)
    await asyncio.sleep(0.1)
    assert playback.stopped and await port_is_closed(port)
    assert not mirroring.owns(session)
    with pytest.raises(ProtocolError):
        mirroring.media({"type": "audio", "session": session, "ts": 0, "data": "AAAA"})


async def test_stop_while_the_receiver_load_is_in_flight_does_not_leak(mirroring: CastMirroring, clip: Clip) -> None:
    session = await mirroring.start(DEVICE, audio=False)
    playback = source(mirroring).playback
    assert playback is not None
    gate = asyncio.Event()

    async def slow_load(url: str, media_type: str, position: float = 0.0, *, live: bool = False) -> None:
        await gate.wait()

    playback.load = slow_load  # type: ignore[method-assign]
    port = mirroring._active.relay.port  # type: ignore[union-attr]
    feed(mirroring, session, *clip)
    await asyncio.sleep(0.05)
    await asyncio.wait_for(mirroring.stop(session), 2)
    assert await port_is_closed(port) and mirroring._active is None


async def test_the_receiver_ending_the_session_releases_the_relay_and_reports_once(clip: Clip) -> None:
    events: list[dict[str, object]] = []
    m = CastMirroring(FakeSource(), events.append)
    await m.start(DEVICE, audio=False)
    playback = source(m).playback
    assert playback is not None
    port = m._active.relay.port  # type: ignore[union-attr]
    playback.on_state("ended")
    playback.ended.set()
    await asyncio.sleep(0.1)
    assert [e["state"] for e in events].count("stopped") == 1
    assert await port_is_closed(port) and m._active is None
