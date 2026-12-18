"""All receivers the host talks to: AirPlay (pyatv) and Google Cast, told apart by device id."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from drift_host.airplay import Device, PyatvReceivers
from drift_host.cast import ID_PREFIX, CastReceivers
from drift_host.mirror.session import Control
from drift_host.playback import Playback, State
from drift_host.protocol import ProtocolError

log = logging.getLogger(__name__)


class AllReceivers:
    def __init__(self, airplay: PyatvReceivers, cast: CastReceivers | None = None) -> None:
        self._airplay = airplay
        self._cast = cast or CastReceivers()

    async def scan(self, listen: float) -> list[Device]:
        # Each kind scans on its own; one failing (no mDNS, a library error) must not hide the other's receivers.
        results = await asyncio.gather(self._airplay.scan(listen), self._cast.scan(listen), return_exceptions=True)
        devices: list[Device] = []
        for kind, result in zip(("airplay", "cast"), results, strict=True):
            if isinstance(result, BaseException):
                log.warning("%s scan failed: %r", kind, result)
            else:
                devices.extend(result)
        return devices

    async def pair(self, device: str, read_pin: Callable[[], Awaitable[str]]) -> None:
        if device.startswith(ID_PREFIX):
            return  # Cast receivers need no pairing
        await self._airplay.pair(device, read_pin)

    async def open_mirror(self, device: str) -> Control:
        if device.startswith(ID_PREFIX):
            raise ProtocolError("mirror_unsupported")
        return await self._airplay.open_mirror(device)

    async def open_playback(self, device: str) -> Control:
        if device.startswith(ID_PREFIX):
            raise ProtocolError("mirror_unsupported")
        return await self._airplay.open_playback(device)

    async def open_stream(self, device: str, on_state: Callable[[State], None]) -> Playback:
        if device.startswith(ID_PREFIX):
            return self._cast.open_stream(device, on_state)
        return await self._airplay.open_stream(device, on_state)

    def receiver_address(self, device: str) -> str:
        return self._cast.address(device)

    async def close(self) -> None:
        await self._cast.close()
        await self._airplay.close()
