"""Google Cast receivers (Chromecast, Android TV, Google TV). The only module that imports pychromecast.

Cast needs no pairing and drift doesn't mirror to it: a Cast receiver only plays a URL it can fetch itself (the
Default Media Receiver), so the extension offers "Play on TV" for MP4 and HLS addresses and nothing else.

pychromecast runs its own threads and blocking calls; everything here crosses to the event loop with
`asyncio.to_thread` (commands) and `loop.call_soon_threadsafe` (the receiver's notifications).
"""

from __future__ import annotations  # TYPE_CHECKING-only names in annotations (Python < 3.14)

import asyncio
import contextlib
import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Protocol

from drift_host.airplay import Device
from drift_host.playback import MediaType, PlaybackError, PlaybackInfo, State
from drift_host.protocol import ProtocolError

if TYPE_CHECKING:
    from pychromecast.models import CastInfo

log = logging.getLogger(__name__)

ID_PREFIX = "cast:"  # device ids: `cast:<uuid>`, so a Cast receiver never collides with an AirPlay identifier
CONNECT_TIMEOUT = 8.0  # seconds to reach the receiver
COMMAND_TIMEOUT = 5.0
TYPE_TIMEOUT = 5.0  # seconds to ask a receiver of an unlisted model what it is
CONTENT_TYPES: dict[MediaType, str] = {"file": "video/mp4", "streaming": "application/x-mpegURL"}


class Chromecast(Protocol):
    """The part of pychromecast's Chromecast that drift uses (a fake in the tests)."""

    @property
    def media_controller(self) -> Any: ...

    def wait(self, timeout: float | None = None) -> None: ...

    def disconnect(self, timeout: float | None = None) -> None: ...

    def quit_app(self, timeout: float = 10.0) -> None: ...


type Connect = Callable[[str, Callable[[str], None]], Chromecast]  # (device id, on_connection(status name))

# pychromecast's connection statuses that mean the receiver is gone. CONNECTING, FAILED and FAILED_RESOLVE are
# attempts (it retries between them), not the end.
_GONE = frozenset({"DISCONNECTED", "LOST"})


def state_of(player_state: object, idle_reason: object) -> State | None:
    """A Cast `playerState` (and `idleReason`) as a drift state; None when it says nothing new (CANCELLED, unknown)."""
    match player_state:
        case "PLAYING":
            return "playing"
        case "PAUSED":
            return "paused"
        case "BUFFERING" | "LOADING":
            return "loading"
        case "IDLE" if idle_reason == "FINISHED":
            return "ended"
        case "IDLE" if idle_reason == "ERROR":
            return "failed"
    return None


class CastPlayback:
    """One URL-playback session on a Cast receiver: the surface `streaming.Streaming` drives (`playback.Playback`)."""

    def __init__(self, connect: Connect, device: str, *, on_state: Callable[[State], None] | None = None) -> None:
        self._connect = connect
        self._device = device
        self._on_state = on_state
        self._loop: asyncio.AbstractEventLoop | None = None
        self._cast: Chromecast | None = None
        self._url: str | None = None
        self._media_type: MediaType = "file"
        self._live = False
        self._ended = asyncio.Event()
        self._stopped = False
        self.state: State | None = None

    @property
    def ended(self) -> asyncio.Event:
        return self._ended

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        try:
            self._cast = await asyncio.to_thread(self._connect, self._device, self._connection)
            await asyncio.to_thread(self._cast.wait, CONNECT_TIMEOUT)
            self._cast.media_controller.register_status_listener(self)
        except BaseException as e:
            await self.stop()  # ends pychromecast's connection thread, which would retry for ever
            if isinstance(e, Exception) and _is_cast_error(e):
                raise PlaybackError(f"receiver did not answer: {e!r}") from e
            raise

    async def load(self, url: str, media_type: MediaType, position: float = 0.0, *, live: bool = False) -> None:
        self._url, self._media_type, self._live = url, media_type, live
        await self._play(position)

    async def replay(self, position: float = 0.0) -> None:
        if self._url is None:
            raise PlaybackError("nothing loaded")
        await self._play(position)

    async def pause(self) -> None:
        await self._send(lambda mc: mc.pause(timeout=COMMAND_TIMEOUT))

    async def resume(self) -> None:
        await self._send(lambda mc: mc.play(timeout=COMMAND_TIMEOUT))

    async def seek(self, position: float) -> float | None:
        await self._send(lambda mc: mc.seek(position, timeout=COMMAND_TIMEOUT))
        return position

    async def info(self) -> PlaybackInfo:
        status = self._media().status
        if status is None:
            return PlaybackInfo(state=None, rate=0.0, position=None, duration=None, buffered=None)
        playing = status.player_state == "PLAYING"
        duration = status.duration if isinstance(status.duration, int | float) and status.duration > 0 else None
        position = status.adjusted_current_time if playing else status.current_time
        return PlaybackInfo(
            state=state_of(status.player_state, status.idle_reason),
            rate=1.0 if playing else 0.0,
            position=float(position) if isinstance(position, int | float) else None,
            duration=float(duration) if duration is not None else None,
            buffered=None,  # Cast doesn't report the loaded range
        )

    async def stop(self) -> None:
        """Stop playback and leave the receiver; safe to call more than once and after a failed start()."""
        if self._stopped:
            return
        self._stopped = True
        cast = self._cast
        if cast is not None:
            with contextlib.suppress(Exception):  # the receiver may already be gone
                await asyncio.wait_for(asyncio.to_thread(cast.quit_app, COMMAND_TIMEOUT), COMMAND_TIMEOUT * 2)
            with contextlib.suppress(Exception):
                await asyncio.wait_for(asyncio.to_thread(cast.disconnect, COMMAND_TIMEOUT), COMMAND_TIMEOUT * 2)
        self._ended.set()
        log.info("cast session stopped")

    # pychromecast listener interface (called on its threads)

    def new_media_status(self, status: Any) -> None:
        state = state_of(getattr(status, "player_state", None), getattr(status, "idle_reason", None))
        if state is not None and self._loop is not None:
            self._loop.call_soon_threadsafe(self._set_state, state)

    def load_media_failed(self, queue_item_id: int, error_code: int) -> None:
        log.info("cast receiver could not load the media (code %s)", error_code)
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._set_state, "failed")

    def _connection(self, status: str) -> None:
        if status in _GONE and self._loop is not None and not self._stopped:
            self._loop.call_soon_threadsafe(self._ended.set)

    # internals

    def _set_state(self, state: State) -> None:
        if self._stopped:
            return
        self.state = state
        if self._on_state is not None:
            self._on_state(state)

    def _media(self) -> Any:
        if self._cast is None:
            raise PlaybackError("not connected")
        return self._cast.media_controller

    async def _play(self, position: float) -> None:
        assert self._url is not None
        url, content_type = self._url, CONTENT_TYPES[self._media_type]
        mc = self._media()
        try:
            await asyncio.wait_for(
                asyncio.to_thread(
                    mc.play_media,
                    url,
                    content_type,
                    current_time=position,
                    autoplay=True,
                    stream_type="LIVE" if self._live else "BUFFERED",
                ),
                COMMAND_TIMEOUT,
            )
        except (TimeoutError, OSError) as e:
            raise PlaybackError("receiver did not accept the media") from e
        except Exception as e:
            if not _is_cast_error(e):
                raise
            raise PlaybackError(f"receiver did not accept the media: {e!r}") from e

    async def _send(self, command: Callable[[Any], None]) -> None:
        mc = self._media()
        try:
            await asyncio.wait_for(asyncio.to_thread(command, mc), COMMAND_TIMEOUT)
        except (TimeoutError, OSError) as e:
            raise PlaybackError("receiver did not answer") from e
        except Exception as e:
            if not _is_cast_error(e):
                raise
            raise PlaybackError(f"receiver did not answer: {e!r}") from e


def _is_cast_error(error: Exception) -> bool:
    from pychromecast.error import PyChromecastError

    return isinstance(error, PyChromecastError)


def _typed(infos: list[CastInfo], zc: Any) -> list[CastInfo]:
    """Fill in `cast_type`. pychromecast only knows it for listed models, so ask the others (many Android TVs)."""
    import pychromecast

    def ask(info: CastInfo) -> CastInfo:
        if info.cast_type:
            return info
        try:
            return pychromecast.dial.get_cast_type(info, zc, timeout=TYPE_TIMEOUT)
        except Exception:  # one odd receiver must not lose the others
            log.warning("could not tell what a Cast receiver is", exc_info=True)
            return replace(info, cast_type="cast")  # as pychromecast does when it can't reach one: better listed

    if not infos:
        return []
    with ThreadPoolExecutor(max_workers=len(infos)) as pool:  # together: the wait doesn't add up per receiver
        return list(pool.map(ask, infos))


class CastReceivers:
    """Cast receivers found by mDNS; `open_stream` connects to one found by the last scan."""

    def __init__(self) -> None:
        self._infos: dict[str, CastInfo] = {}
        self._zeroconf: Any = None
        self._lock = threading.Lock()

    async def scan(self, listen: float) -> list[Device]:
        devices = await asyncio.to_thread(self._discover, listen)
        return devices

    def _discover(self, listen: float) -> list[Device]:
        import pychromecast

        # A responder of its own: stop_discovery() closes the one it is given, and connecting still needs `_zc()`.
        zc = pychromecast.discovery.create_zeroconf()
        browser = None
        try:
            infos, browser = pychromecast.discovery.discover_chromecasts(timeout=listen, zeroconf_instance=zc)
            infos = _typed(infos, zc)
        finally:
            if browser is None:
                zc.close()
            else:
                browser.stop_discovery()
        devices = []
        for info in infos:
            if info.cast_type != "cast":  # speakers ("audio") and groups don't play video
                continue
            device_id = f"{ID_PREFIX}{info.uuid}"
            self._infos[device_id] = info
            devices.append(
                Device(
                    id=device_id,
                    name=info.friendly_name or "Cast receiver",
                    model=info.model_name or "Cast",
                    mirror=True,  # through a live HLS stream drift-host serves (cast_mirroring.py)
                    paired=True,  # Cast has no pairing
                )
            )
        return devices

    def address(self, device: str) -> str:
        """The IP address of a receiver found by the last scan."""
        if device not in self._infos:
            raise ProtocolError("unknown_device")
        return str(self._infos[device].host)

    def open_stream(self, device: str, on_state: Callable[[State], None]) -> CastPlayback:
        if device not in self._infos:
            raise ProtocolError("unknown_device")
        return CastPlayback(self._connect, device, on_state=on_state)

    def _zc(self) -> Any:
        """The mDNS responder for connecting, on IPv4 only (the way pychromecast does it)."""
        import zeroconf

        with self._lock:
            if self._zeroconf is None:
                self._zeroconf = zeroconf.Zeroconf(ip_version=zeroconf.IPVersion.V4Only)
            return self._zeroconf

    def _connect(self, device: str, on_connection: Callable[[str], None]) -> Chromecast:
        import pychromecast
        from pychromecast.socket_client import ConnectionStatusListener

        class _Connection(ConnectionStatusListener):
            def new_connection_status(self, status: Any) -> None:
                on_connection(str(status.status))

        info = self._infos[device]
        cast = pychromecast.get_chromecast_from_cast_info(info, self._zc(), tries=2, retry_wait=1.0)
        cast.socket_client.register_connection_listener(_Connection())
        cast.start()
        return cast

    async def close(self) -> None:
        zc, self._zeroconf = self._zeroconf, None
        if zc is not None:
            await asyncio.to_thread(zc.close)
