import io
from pathlib import Path

import av
import pytest

from drift_host.mirror import fmp4
from drift_host.mirror.mp4 import read_clip, read_samples
from drift_host.mirror.packets import VideoConfig


def make_clip(path: Path, frames: int = 60, fps: int = 30) -> None:
    """A real H.264 clip without B-frames, keyframe every 15 frames."""
    with av.open(str(path), "w") as container:
        stream = container.add_stream("libx264", rate=fps)
        stream.width, stream.height, stream.pix_fmt = 320, 240, "yuv420p"
        stream.options = {"bf": "0", "g": "15", "preset": "ultrafast", "tune": "zerolatency"}
        for i in range(frames):
            frame = av.VideoFrame.from_ndarray(
                __import__("numpy").full((240, 320, 3), (i * 4) % 256, dtype="uint8"), format="rgb24"
            )
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)


def video_samples(path: Path) -> tuple[VideoConfig, list[fmp4.VideoSample]]:
    clip = read_clip(path)
    data = list(read_samples(path, clip.samples))
    samples = []
    for i, sample in enumerate(clip.samples):
        nxt = (
            clip.samples[i + 1].time
            if i + 1 < len(clip.samples)
            else sample.time + (clip.samples[1].time - clip.samples[0].time)
        )
        samples.append(fmp4.VideoSample(data[i], round((nxt - sample.time) * fmp4.VIDEO_TIMESCALE), sample.keyframe))
    return clip.config, samples


def segments(samples: list[fmp4.VideoSample]) -> list[list[fmp4.VideoSample]]:
    out: list[list[fmp4.VideoSample]] = []
    for s in samples:
        if s.keyframe or not out:
            out.append([])
        out[-1].append(s)
    return out


@pytest.fixture(scope="module")
def clip(tmp_path_factory: pytest.TempPathFactory) -> tuple[VideoConfig, list[fmp4.VideoSample]]:
    path = tmp_path_factory.mktemp("clip") / "clip.mp4"
    make_clip(path)
    return video_samples(path)


def mux(config: VideoConfig, samples: list[fmp4.VideoSample]) -> bytes:
    out = fmp4.init_segment(config, None)
    start = 0
    for n, group in enumerate(segments(samples), 1):
        out += fmp4.fragment(n, group, start)
        start += sum(s.duration for s in group)
    return out


def test_the_fragmented_stream_decodes_to_the_same_frames(clip: tuple[VideoConfig, list[fmp4.VideoSample]]) -> None:
    config, samples = clip
    with av.open(io.BytesIO(mux(config, samples)), "r") as container:
        frames = [f for f in container.decode(video=0)]
    assert len(frames) == len(samples) == 60
    assert (frames[0].width, frames[0].height) == (320, 240)


def test_the_init_segment_describes_the_video_track(clip: tuple[VideoConfig, list[fmp4.VideoSample]]) -> None:
    config, _ = clip
    with av.open(io.BytesIO(fmp4.init_segment(config, None) + fmp4.fragment(1, clip[1][:15], 0)), "r") as container:
        stream = container.streams.video[0]
        assert stream.codec_context.name == "h264"
        assert (stream.codec_context.width, stream.codec_context.height) == (320, 240)


def test_a_later_fragment_starts_at_its_decode_time(clip: tuple[VideoConfig, list[fmp4.VideoSample]]) -> None:
    config, samples = clip
    with av.open(io.BytesIO(mux(config, samples)), "r") as container:
        packets = [p for p in container.demux(video=0) if p.pts is not None]
    times = [float(p.pts * p.time_base) for p in packets if p.time_base is not None and p.pts is not None]
    assert times == sorted(times)
    assert abs(times[15] - 0.5) < 0.01  # 15 frames at 30 fps


def aac_frames(seconds: float = 2.0, rate: int = 44100) -> tuple[fmp4.AacConfig, list[bytes]]:
    """Raw AAC-LC frames and their AudioSpecificConfig, from ffmpeg's encoder."""
    import numpy as np

    codec = av.codec.CodecContext.create("aac", "w")
    codec.sample_rate, codec.layout, codec.format = rate, "stereo", "fltp"
    codec.open()
    frames, count = [], int(seconds * rate)
    tone = np.sin(2 * np.pi * 440 * np.arange(count) / rate).astype("float32")
    for start in range(0, count - 1023, 1024):
        chunk = np.stack([tone[start : start + 1024]] * 2)
        audio = av.AudioFrame.from_ndarray(chunk, format="fltp", layout="stereo")
        audio.sample_rate, audio.pts = rate, start
        frames += [bytes(p) for p in codec.encode(audio)]
    return fmp4.AacConfig(bytes(codec.extradata or b""), rate, 2), frames


def test_audio_and_video_share_the_stream_and_both_decode(clip: tuple[VideoConfig, list[fmp4.VideoSample]]) -> None:
    config, samples = clip
    audio_config, frames = aac_frames()
    out = fmp4.init_segment(config, audio_config)
    start, per_segment = 0, 43
    for n, group in enumerate(segments(samples), 1):
        out += fmp4.fragment(
            n, group, start, frames[(n - 1) * per_segment : n * per_segment], (n - 1) * per_segment * 1024
        )
        start += sum(s.duration for s in group)
    with av.open(io.BytesIO(out), "r") as container:
        assert container.streams.audio[0].codec_context.name == "aac"
        assert container.streams.audio[0].codec_context.sample_rate == 44100
        video = [f for f in container.decode(video=0)]
    with av.open(io.BytesIO(out), "r") as container:
        audio = [f for f in container.decode(audio=0)]
    assert len(video) == 60
    assert sum(f.samples for f in audio) >= 1024 * 40  # the segments carried 4 x 43 frames at most; decoding sees them
