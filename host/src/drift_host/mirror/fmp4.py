"""Fragmented MP4 (CMAF) for live HLS: one init segment, then a moof+mdat fragment per segment.

Video is the browser encoder's H.264 / HEVC (avcC / hvcC record, length-prefixed access units, no B-frames: decode
order is display order). Audio, when present, is raw AAC-LC frames (1024 samples each) with their AudioSpecificConfig.
Used by `cast_mirroring.py`: a Cast receiver plays the segments as a live stream.
"""

import struct
from dataclasses import dataclass

from drift_host.mirror.packets import VideoConfig

VIDEO_TIMESCALE = 90_000
VIDEO_TRACK = 1
AUDIO_TRACK = 2
AAC_FRAME_SAMPLES = 1024

_SYNC = 0x02000000  # sample_depends_on = 2 (no other sample needed): a keyframe
_NON_SYNC = 0x01010000  # depends on others, is not a sync sample


@dataclass(frozen=True)
class AacConfig:
    config: bytes  # AudioSpecificConfig
    rate: int
    channels: int


@dataclass(frozen=True)
class VideoSample:
    data: bytes  # length-prefixed NAL units
    duration: int  # VIDEO_TIMESCALE ticks
    keyframe: bool


def box(kind: bytes, *payload: bytes) -> bytes:
    body = b"".join(payload)
    return struct.pack(">I4s", 8 + len(body), kind) + body


def full_box(kind: bytes, version: int, flags: int, *payload: bytes) -> bytes:
    return box(kind, struct.pack(">I", version << 24 | flags), *payload)


_MATRIX = struct.pack(">9I", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)


def init_segment(video: VideoConfig, audio: AacConfig | None) -> bytes:
    """ftyp + moov for the tracks; no samples (they come in fragments)."""
    ftyp = box(b"ftyp", b"iso6", struct.pack(">I", 0), b"iso6", b"cmfc", b"isom")
    traks = [_video_trak(video)]
    trexes = [_trex(VIDEO_TRACK)]
    if audio is not None:
        traks.append(_audio_trak(audio))
        trexes.append(_trex(AUDIO_TRACK))
    next_track = 3 if audio is not None else 2
    mvhd = full_box(
        b"mvhd", 0, 0, struct.pack(">IIII", 0, 0, 1000, 0), struct.pack(">IH2x8x", 0x10000, 0x0100), _MATRIX,
        b"\0" * 24, struct.pack(">I", next_track),
    )  # fmt: skip
    return ftyp + box(b"moov", mvhd, *traks, box(b"mvex", *trexes))


def _trex(track: int) -> bytes:
    return full_box(b"trex", 0, 0, struct.pack(">IIIII", track, 1, 0, 0, 0))


def _tkhd(track: int, width: int, height: int, volume: int) -> bytes:
    return full_box(
        b"tkhd", 0, 3,
        struct.pack(">IIII", 0, 0, track, 0), struct.pack(">I", 0), b"\0" * 8, struct.pack(">hhhH", 0, 0, volume, 0),
        _MATRIX, struct.pack(">II", width << 16, height << 16),
    )  # fmt: skip


def _mdhd(timescale: int) -> bytes:
    return full_box(b"mdhd", 0, 0, struct.pack(">IIIIHH", 0, 0, timescale, 0, 0x55C4, 0))  # language "und"


def _hdlr(kind: bytes, name: bytes) -> bytes:
    return full_box(b"hdlr", 0, 0, struct.pack(">I4s", 0, kind), b"\0" * 12, name + b"\0")


_DINF = box(b"dinf", full_box(b"dref", 0, 0, struct.pack(">I", 1), full_box(b"url ", 0, 1)))


def _empty_tables() -> list[bytes]:
    return [
        full_box(b"stts", 0, 0, struct.pack(">I", 0)),
        full_box(b"stsc", 0, 0, struct.pack(">I", 0)),
        full_box(b"stsz", 0, 0, struct.pack(">II", 0, 0)),
        full_box(b"stco", 0, 0, struct.pack(">I", 0)),
    ]


def _video_trak(video: VideoConfig) -> bytes:
    avc = video.codec == "h264"
    entry = box(
        b"avc1" if avc else b"hvc1",
        b"\0" * 6, struct.pack(">H", 1), b"\0" * 16, struct.pack(">HH", video.width, video.height),
        struct.pack(">II", 0x480000, 0x480000), struct.pack(">I", 0), struct.pack(">H", 1), b"\0" * 32,
        struct.pack(">Hh", 0x18, -1), box(b"avcC" if avc else b"hvcC", video.record),
    )  # fmt: skip
    stbl = box(b"stbl", full_box(b"stsd", 0, 0, struct.pack(">I", 1), entry), *_empty_tables())
    minf = box(b"minf", full_box(b"vmhd", 0, 1, b"\0" * 8), _DINF, stbl)
    mdia = box(b"mdia", _mdhd(VIDEO_TIMESCALE), _hdlr(b"vide", b"drift video"), minf)
    return box(b"trak", _tkhd(VIDEO_TRACK, video.width, video.height, 0), mdia)


def _descriptor(tag: int, body: bytes) -> bytes:
    return bytes([tag]) + _length(len(body)) + body


def _length(n: int) -> bytes:
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def _esds(audio: AacConfig) -> bytes:
    decoder_config = _descriptor(0x05, audio.config)
    decoder = _descriptor(0x04, struct.pack(">BB3sII", 0x40, 0x15, b"\0\0\0", 0, 0) + decoder_config)
    sl = _descriptor(0x06, b"\x02")
    return full_box(b"esds", 0, 0, _descriptor(0x03, struct.pack(">HB", 2, 0) + decoder + sl))


def _audio_trak(audio: AacConfig) -> bytes:
    entry = box(
        b"mp4a",
        b"\0" * 6, struct.pack(">H", 1), b"\0" * 8, struct.pack(">HH", audio.channels, 16), struct.pack(">I", 0),
        struct.pack(">I", audio.rate << 16), _esds(audio),
    )  # fmt: skip
    stbl = box(b"stbl", full_box(b"stsd", 0, 0, struct.pack(">I", 1), entry), *_empty_tables())
    minf = box(b"minf", full_box(b"smhd", 0, 0, b"\0" * 4), _DINF, stbl)
    mdia = box(b"mdia", _mdhd(audio.rate), _hdlr(b"soun", b"drift audio"), minf)
    return box(b"trak", _tkhd(AUDIO_TRACK, 0, 0, 0x0100), mdia)


def fragment(
    sequence: int,
    video: list[VideoSample],
    video_start: int,
    audio: list[bytes] | None = None,
    audio_start: int = 0,
    audio_rate: int = 44100,
) -> bytes:
    """moof + mdat for one segment. `video_start` is the first sample's decode time in VIDEO_TIMESCALE ticks and
    `audio_start` the first AAC frame's in samples at `audio_rate`."""
    tracks: list[tuple[int, int, list[tuple[int, int, int]], list[bytes]]] = [
        (VIDEO_TRACK, video_start, [(s.duration, len(s.data), _SYNC if s.keyframe else _NON_SYNC) for s in video],
         [s.data for s in video]),
    ]  # fmt: skip
    if audio:
        tracks.append(
            (AUDIO_TRACK, audio_start, [(AAC_FRAME_SAMPLES, len(frame), _SYNC) for frame in audio], list(audio))
        )

    def moof(offsets: list[int]) -> bytes:
        mfhd = full_box(b"mfhd", 0, 0, struct.pack(">I", sequence + 1))  # numbers start at 1
        trafs = []
        for (track, start, entries, _), offset in zip(tracks, offsets, strict=True):
            tfhd = full_box(b"tfhd", 0, 0x020000, struct.pack(">I", track))  # default-base-is-moof
            tfdt = full_box(b"tfdt", 1, 0, struct.pack(">Q", start))
            body = b"".join(struct.pack(">III", d, size, flags) for d, size, flags in entries)
            # data offset + per-sample duration, size and flags
            trun = full_box(b"trun", 0, 0x000701, struct.pack(">Ii", len(entries), offset), body)
            trafs.append(box(b"traf", tfhd, tfdt, trun))
        return box(b"moof", mfhd, *trafs)

    size = len(moof([0] * len(tracks)))  # offsets don't change the box size
    offsets, position = [], size + 8  # + the mdat header
    for _, _, _, payload in tracks:
        offsets.append(position)
        position += sum(len(p) for p in payload)
    data = b"".join(p for _, _, _, payload in tracks for p in payload)
    return moof(offsets) + struct.pack(">I4s", 8 + len(data), b"mdat") + data
