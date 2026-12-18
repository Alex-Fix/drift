"""A tiny HTTP server for one live HLS stream, for a Cast receiver to fetch.

Rules (CLAUDE.md): bind only to the address facing the receiver, answer only that receiver's address, serve only the
session's own random-token paths, and stop with the session. Nothing else is served: no directory listing, no files
from disk, only the in-memory playlist, init segment and the last few media segments.
"""

import asyncio
import contextlib
import logging
import math
import re
import secrets
import socket
from collections import deque
from dataclasses import dataclass

log = logging.getLogger(__name__)

WINDOW = 6  # segments kept (and listed in the playlist)
MAX_REQUEST = 8192
REQUEST_TIMEOUT = 5.0
MAX_CONNECTIONS = 16
_NAME = re.compile(r"(live\.m3u8|init-[0-9]{1,9}\.mp4|seg-[0-9]{1,9}\.m4s)")
_TYPES = {"m3u8": "application/vnd.apple.mpegurl", "mp4": "video/mp4", "m4s": "video/iso.segment"}


@dataclass(frozen=True)
class Segment:
    sequence: int
    duration: float  # seconds
    data: bytes
    epoch: int = 0  # which init segment (decoder setup) it belongs to


class LiveStream:
    """The playlist and files of one live stream: init segments (one per decoder setup, so a resolution change starts a
    new epoch) and a sliding window of media segments."""

    def __init__(self) -> None:
        self.inits: dict[int, bytes] = {}
        self._segments: deque[Segment] = deque(maxlen=WINDOW)
        self._target = 2  # never decreases
        self._dropped_breaks = 0  # discontinuities that slid out of the window

    def add_init(self, epoch: int, data: bytes) -> None:
        self.inits[epoch] = data

    def add(self, segment: Segment) -> None:
        if len(self._segments) == self._segments.maxlen:
            oldest, following = self._segments[0], self._segments[1]
            if following.epoch != oldest.epoch:
                self._dropped_breaks += 1
        self._segments.append(segment)
        live = {s.epoch for s in self._segments}
        for epoch in [e for e in self.inits if e not in live and e < min(live)]:
            del self.inits[epoch]

    @property
    def segments(self) -> int:
        return len(self._segments)

    def playlist(self) -> bytes:
        segments = list(self._segments)
        self._target = max(self._target, math.ceil(max((s.duration for s in segments), default=2)))
        target = self._target
        lines = [
            "#EXTM3U",
            "#EXT-X-VERSION:7",
            f"#EXT-X-TARGETDURATION:{target}",
            f"#EXT-X-MEDIA-SEQUENCE:{segments[0].sequence if segments else 0}",
            f"#EXT-X-DISCONTINUITY-SEQUENCE:{self._dropped_breaks}",
        ]
        epoch = None
        for s in segments:
            if s.epoch != epoch:
                if epoch is not None:
                    lines.append("#EXT-X-DISCONTINUITY")
                lines.append(f'#EXT-X-MAP:URI="init-{s.epoch}.mp4"')
                epoch = s.epoch
            lines += [f"#EXTINF:{s.duration:.3f},", f"seg-{s.sequence}.m4s"]
        return ("\n".join(lines) + "\n").encode()

    def get(self, name: str) -> tuple[bytes, str] | None:
        if name == "live.m3u8":
            return self.playlist(), _TYPES["m3u8"]
        if name.startswith("init-"):
            init = self.inits.get(int(name[5:-4]))
            return (init, _TYPES["mp4"]) if init is not None else None
        for s in self._segments:
            if name == f"seg-{s.sequence}.m4s":
                return s.data, _TYPES["m4s"]
        return None


def local_address_facing(host: str) -> str:
    """This computer's address on the network that reaches `host` (no packet is sent)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((host, 9))
        return str(s.getsockname()[0])


class Relay:
    def __init__(self, stream: LiveStream, bind: str, receiver: str) -> None:
        self._stream = stream
        self._bind = bind
        self._receiver = receiver  # the only address that gets an answer
        self._token = secrets.token_urlsafe(16)
        self._server: asyncio.Server | None = None
        self._connections = 0
        self._writers: set[asyncio.StreamWriter] = set()
        self._widest = 2  # TARGETDURATION never decreases (HLS)
        self.port = 0

    @property
    def playlist_url(self) -> str:
        return f"http://{self._bind}:{self.port}/{self._token}/live.m3u8"

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, self._bind, 0)
        self.port = self._server.sockets[0].getsockname()[1]
        log.info("relay listening on %s:%d for %s", self._bind, self.port, self._receiver)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            for writer in list(self._writers):  # wait_closed() would wait for them
                with contextlib.suppress(Exception):
                    writer.transport.abort()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self._server.wait_closed(), 2.0)
            self._server = None

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        self._writers.add(writer)
        try:
            if peer is None or peer[0] != self._receiver or self._connections >= MAX_CONNECTIONS:
                return  # not the receiver: close without an answer
            self._connections += 1
            try:
                await asyncio.wait_for(self._serve(reader, writer), REQUEST_TIMEOUT * 4)
            finally:
                self._connections -= 1
        except (TimeoutError, ConnectionError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        finally:
            self._writers.discard(writer)
            with contextlib.suppress(Exception):
                writer.close()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), REQUEST_TIMEOUT)
        if len(head) > MAX_REQUEST:
            return
        line = head.split(b"\r\n", 1)[0].decode("latin-1")
        parts = line.split(" ")
        if len(parts) != 3 or parts[0] not in ("GET", "HEAD"):
            await self._reply(writer, 405, b"", "text/plain", head_only=False)
            return
        head_only = parts[0] == "HEAD"
        pieces = parts[1].split("?", 1)[0].split("/")
        if (
            len(pieces) != 3
            or pieces[0] != ""
            or not secrets.compare_digest(pieces[1].encode("utf-8", "replace"), self._token.encode())
        ):
            await self._reply(writer, 404, b"", "text/plain", head_only=head_only)
            return
        found = self._stream.get(pieces[2]) if _NAME.fullmatch(pieces[2]) else None
        if found is None:
            await self._reply(writer, 404, b"", "text/plain", head_only=head_only)
            return
        await self._reply(writer, 200, found[0], found[1], head_only=head_only)

    @staticmethod
    async def _reply(writer: asyncio.StreamWriter, status: int, body: bytes, kind: str, *, head_only: bool) -> None:
        reason = {200: "OK", 404: "Not Found", 405: "Method Not Allowed"}[status]
        writer.write(
            (
                f"HTTP/1.1 {status} {reason}\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n"
                "Cache-Control: no-store\r\nAccess-Control-Allow-Origin: *\r\nConnection: close\r\n\r\n"
            ).encode()
        )
        if not head_only:
            writer.write(body)
        await writer.drain()
