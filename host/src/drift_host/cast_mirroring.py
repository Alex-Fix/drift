"""Mirroring to a Google Cast receiver: the browser's encoded frames become a live HLS stream the receiver fetches.

Cast has no public mirroring protocol, so drift-host cuts the same `video`/`audio` notifications AirPlay mirroring uses
into 2-second CMAF segments (`mirror/fmp4.py`), serves them on the LAN to the receiver only (`relay.py`) and tells the
receiver to play the live playlist (`cast.CastPlayback`). The picture is a few seconds behind the page.
"""

import asyncio
import base64
import binascii
import contextlib
import logging
import secrets
import struct
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol, cast

from drift_host.mirror import fmp4
from drift_host.mirror.packets import VideoConfig
from drift_host.playback import Playback, PlaybackError, State
from drift_host.protocol import ProtocolError
from drift_host.relay import LiveStream, Relay, Segment, local_address_facing

log = logging.getLogger(__name__)

SEGMENT_SECONDS = 2.0  # cut at the first keyframe after this long
LIVE_AFTER = 2  # segments ready before the receiver is told to play (a live player starts a few segments in)
GO_LIVE_TIMEOUT = 20.0  # seconds to the first segments (the browser sends a keyframe at least every few seconds)
PLAY_TIMEOUT = 15.0  # seconds from the load until the receiver must be playing
AAC_44100_STEREO = fmp4.AacConfig(bytes([0x12, 0x10]), 44100, 2)  # AudioSpecificConfig: AAC-LC, 44.1 kHz, 2 channels
MAX_FRAME_TICKS = 5 * fmp4.VIDEO_TIMESCALE  # longest a frame may last
MAX_SEGMENT_TICKS = 12 * fmp4.VIDEO_TIMESCALE  # a segment without a keyframe this long is dropped
MAX_PENDING_AUDIO = 400  # AAC frames (~9 s) waiting for their segment


class CastSource(Protocol):
    """What the session needs from the receivers (`receivers.AllReceivers`)."""

    def receiver_address(self, device: str) -> str: ...

    async def open_stream(self, device: str, on_state: Callable[[State], None]) -> Playback: ...


class Segmenter:
    """Cuts timed samples into segments. Video starts every segment on a keyframe; audio frames go to the segment
    their start time falls in. Pure: no I/O, so it is tested apart from the network."""

    def __init__(self, audio: bool) -> None:
        self.audio = audio
        self.config: VideoConfig | None = None
        self.epoch = -1
        self._first_ts: int | None = None  # µs of the first video frame
        self._audio_base: int | None = None  # samples between the first video frame and the first AAC frame
        self._audio_index = 0
        self._early: deque[tuple[int, bytes]] = deque(maxlen=MAX_PENDING_AUDIO)  # (ts, AAC frame) before video
        self._pending: tuple[bytes, int, bool] | None = None  # (data, 90 kHz time, keyframe)
        self._segment: list[fmp4.VideoSample] = []
        self._segment_start = 0
        self._segment_ticks = 0
        self._frames: deque[tuple[int, bytes]] = deque()  # (start in samples, AAC frame)
        self._sequence = 0

    def video(
        self, data: bytes, ts: int, key: bool, config: VideoConfig | None
    ) -> tuple[list[tuple[int, bytes]], list[Segment]]:
        """A video frame. Returns (new init segments as (epoch, bytes), finished segments)."""
        inits: list[tuple[int, bytes]] = []
        done: list[Segment] = []
        if config is not None and config != self.config:
            if self.config is not None:
                if self._pending is not None:  # its last frame, shown for one frame time
                    pdata, _, pkey = self._pending
                    self._segment.append(fmp4.VideoSample(pdata, MAX_FRAME_TICKS // 150, pkey))
                    self._segment_ticks += MAX_FRAME_TICKS // 150
                done += self._flush()  # the old setup's last segment, before the new init
            self.config = config
            self.epoch += 1
            inits.append((self.epoch, fmp4.init_segment(config, AAC_44100_STEREO if self.audio else None)))
            self._pending = None  # a new setup starts on its own keyframe
        if self.config is None or (self._pending is None and not self._segment and not key):
            return inits, done  # nothing can start before a keyframe
        if self._first_ts is None:
            self._first_ts = ts
            # The video encoder takes a while to deliver its first frame; the sound captured meanwhile is still wanted.
            while self._early:
                audio_ts, frame = self._early.popleft()
                self.audio_frame(frame, audio_ts)
        t = max(0, (ts - self._first_ts) * fmp4.VIDEO_TIMESCALE // 1_000_000)
        if self._pending is not None:
            pdata, pt, pkey = self._pending
            duration = min(max(1, t - pt), MAX_FRAME_TICKS)  # a gap in the capture clock isn't a long frame
            self._segment.append(fmp4.VideoSample(pdata, duration, pkey))
            self._segment_ticks += duration
            if self._segment_ticks > MAX_SEGMENT_TICKS and not key:
                self._segment, self._segment_ticks, self._pending = [], 0, None  # no keyframe for too long: start over
                return inits, done
        if key and self._segment and self._segment_ticks >= SEGMENT_SECONDS * fmp4.VIDEO_TIMESCALE:
            done += self._flush(next_start=t)
        if not self._segment:
            self._segment_start = t
        self._pending = (data, t, key)
        return inits, done

    def audio_frame(self, data: bytes, ts: int) -> None:
        if not self.audio:
            return
        if self._first_ts is None:
            self._early.append((ts, data))  # nothing to align to yet
            return
        if self._audio_base is None:
            if ts < self._first_ts:
                return  # from before the picture starts
            self._audio_base = (ts - self._first_ts) * AAC_44100_STEREO.rate // 1_000_000
        self._frames.append((self._audio_base + self._audio_index * fmp4.AAC_FRAME_SAMPLES, data))
        self._audio_index += 1
        while len(self._frames) > MAX_PENDING_AUDIO:
            self._frames.popleft()

    def _flush(self, next_start: int | None = None) -> list[Segment]:
        if not self._segment:
            return []
        end = self._segment_start + self._segment_ticks
        taken: list[bytes] = []
        first = 0
        rate = AAC_44100_STEREO.rate
        while self._frames and self._frames[0][0] * fmp4.VIDEO_TIMESCALE // rate < end:
            start, frame = self._frames.popleft()
            if not taken:
                first = start
            taken.append(frame)
        data = fmp4.fragment(self._sequence, self._segment, self._segment_start, taken or None, first, rate)
        segment = Segment(self._sequence, self._segment_ticks / fmp4.VIDEO_TIMESCALE, data, self.epoch)
        self._sequence += 1
        self._segment = []
        self._segment_ticks = 0
        if next_start is not None:
            self._segment_start = next_start
        return [segment]


@dataclass
class _Active:
    id: str
    playback: Playback
    relay: Relay
    stream: LiveStream
    segmenter: Segmenter
    config: VideoConfig | None = None
    dropped: int = 0
    stopping: bool = False
    playing: asyncio.Event = field(default_factory=asyncio.Event)
    ready: asyncio.Event = field(default_factory=asyncio.Event)  # the first segments exist
    tasks: list[asyncio.Task[None]] = field(default_factory=list)


class CastMirroring:
    def __init__(self, receivers: CastSource, emit: Callable[[dict[str, object]], None]) -> None:
        self._receivers = receivers
        self._emit = emit
        self._active: _Active | None = None
        self._lock = asyncio.Lock()  # start, stop and close never overlap

    async def start(self, device: str, *, audio: bool) -> str:
        """Start mirroring to the Cast receiver `device` (replacing any session); returns the session id."""
        async with self._lock:
            return await self._start(device, audio=audio)

    async def _start(self, device: str, *, audio: bool) -> str:
        address = self._receivers.receiver_address(device)
        try:
            bind = local_address_facing(address)
        except OSError as e:  # e.g. an IPv6 address: the relay is IPv4 only
            raise ProtocolError("device_unreachable") from e
        if self._active is not None:
            await self._end(self._active, reason=None)
        stream = LiveStream()
        relay = Relay(stream, bind, address)
        active: _Active  # bound below; the receiver reports no state before the load
        playback = await self._receivers.open_stream(device, lambda state: self._on_state(active, state))
        active = _Active(secrets.token_hex(16), playback, relay, stream, Segmenter(audio))
        self._active = active
        try:
            await relay.start()
            await playback.start()
        except (OSError, PlaybackError) as e:
            log.info("cast mirroring did not start: %r", e)
            await self._end(active, reason=None, report=False)
            raise ProtocolError("device_unreachable" if isinstance(e, OSError) else "mirror_failed") from e
        except BaseException:
            await self._end(active, reason=None, report=False)
            raise
        active.tasks = [asyncio.create_task(self._go_live(active)), asyncio.create_task(self._watch(active))]
        self._status(active, "mirroring")
        return active.id

    async def stop(self, session_id: str) -> None:
        async with self._lock:
            await self._end(self._current(session_id), reason=None)

    async def close(self) -> None:
        async with self._lock:
            if self._active is not None:
                await self._end(self._active, reason=None)

    def owns(self, session_id: str) -> bool:
        return self._active is not None and self._active.id == session_id and not self._active.stopping

    def media(self, message: dict[str, object]) -> None:
        """A `video` or `audio` notification (already validated). Never blocks."""
        active = self._current(cast(str, message["session"]))
        try:
            data = base64.b64decode(cast(str, message["data"]), validate=True)
            ts = cast(int, message["ts"])
            if message["type"] == "audio":
                active.segmenter.audio_frame(data, ts)
                return
            config = _config(message.get("config"))
            inits, segments = active.segmenter.video(data, ts, cast(bool, message["key"]), config)
        except (ValueError, binascii.Error, struct.error):
            active.dropped += 1
            return
        for epoch, init in inits:
            active.stream.add_init(epoch, init)
        for segment in segments:
            active.stream.add(segment)
        if active.stream.segments >= LIVE_AFTER:
            active.ready.set()
        if config is not None and config != active.config:
            active.config = config
            self._status(active, "mirroring")

    def _current(self, session_id: str) -> _Active:
        if self._active is None or self._active.id != session_id or self._active.stopping:
            raise ProtocolError("session_unknown")
        return self._active

    def _on_state(self, active: _Active, state: State) -> None:
        if active.stopping:
            return
        if state == "playing":
            active.playing.set()
        elif state in ("failed", "ended"):
            active.tasks.append(asyncio.create_task(self._end(active, reason="mirror_failed")))

    async def _go_live(self, active: _Active) -> None:
        """Wait for the first segments, then have the receiver play the live playlist."""
        try:
            async with asyncio.timeout(GO_LIVE_TIMEOUT):
                await active.ready.wait()
        except TimeoutError:
            log.info("no video reached the relay in %.0f s", GO_LIVE_TIMEOUT)
            await self._end(active, reason="mirror_failed")
            return
        try:
            await active.playback.load(active.relay.playlist_url, "streaming", 0.0, live=True)
            async with asyncio.timeout(PLAY_TIMEOUT):
                await active.playing.wait()
        except (PlaybackError, TimeoutError) as e:
            log.info("receiver did not play the live stream: %r", e)
            await self._end(active, reason="mirror_failed")

    async def _watch(self, active: _Active) -> None:
        await active.playback.ended.wait()
        if not active.stopping:
            log.info("receiver ended the cast mirroring session")
            await self._end(active, reason="mirror_failed")

    async def _end(self, active: _Active, *, reason: Literal["mirror_failed"] | None, report: bool = True) -> None:
        if active.stopping:
            return
        active.stopping = True
        current = asyncio.current_task()
        others = [t for t in active.tasks if t is not current]
        for task in others:
            task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.gather(*others, return_exceptions=True)
        try:
            await active.playback.stop()
        finally:
            await active.relay.stop()
            if self._active is active:
                self._active = None
        if report:
            self._status(active, "stopped", reason=reason)

    def _status(self, active: _Active, state: str, *, reason: str | None = None) -> None:
        event: dict[str, object] = {"type": "mirror_status", "session": active.id, "state": state}
        if reason is not None:
            event["reason"] = reason
        if active.config is not None:
            event.update(codec=active.config.codec, width=active.config.width, height=active.config.height)
        event["dropped"] = active.dropped
        self._emit(event)


def _config(value: object) -> VideoConfig | None:
    if not isinstance(value, dict):
        return None
    return VideoConfig(
        cast(Literal["h264", "hevc"], value["codec"]),
        base64.b64decode(cast(str, value["record"]), validate=True),
        cast(int, value["width"]),
        cast(int, value["height"]),
    )
