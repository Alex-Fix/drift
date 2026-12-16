import io
import struct

import pytest

from drift_host import messaging
from drift_host.protocol import ProtocolError, parse


def frame(payload: bytes) -> bytes:
    return struct.pack("=I", len(payload)) + payload


def test_frame_round_trips() -> None:
    encoded = messaging.encode({"v": 1, "type": "hello", "id": "1"})
    assert messaging.decode(messaging.read_frame(io.BytesIO(encoded)) or b"") == {"v": 1, "type": "hello", "id": "1"}


def test_closed_pipe_reads_as_none() -> None:
    assert messaging.read_frame(io.BytesIO(b"")) is None


def test_oversized_message_is_rejected_before_reading_it() -> None:
    stream = io.BytesIO(struct.pack("=I", messaging.MAX_INCOMING + 1))
    with pytest.raises(ProtocolError) as e:
        messaging.read_frame(stream)
    assert e.value.code == "message_too_large"


def test_truncated_payload_ends_the_session() -> None:
    with pytest.raises(EOFError):
        messaging.read_frame(io.BytesIO(struct.pack("=I", 10) + b"{}"))


@pytest.mark.parametrize("payload", [b"\xff\xfe", b"{", b'{"v": NaN}'])
def test_undecodable_payload_is_invalid(payload: bytes) -> None:
    with pytest.raises(ProtocolError) as e:
        messaging.decode(payload)
    assert e.value.code == "invalid_message"


def test_oversized_outgoing_message_is_refused() -> None:
    with pytest.raises(ProtocolError):
        messaging.encode({"v": 1, "type": "ok", "id": "x" * messaging.MAX_OUTGOING})


def test_non_finite_number_is_refused_as_invalid_message() -> None:
    session = "0123456789abcdef0123456789abcdef"
    seek = f'{{"v":1,"type":"stream_control","id":"1","session":"{session}","action":"seek","position":1e999}}'.encode()
    with pytest.raises(ProtocolError) as e:
        parse(messaging.decode(seek))
    assert e.value.code == "invalid_message"


def test_deeply_nested_payload_is_invalid_not_a_crash() -> None:
    with pytest.raises(ProtocolError) as e:
        messaging.decode(b"[" * 100_000)
    assert e.value.code == "invalid_message"


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
def test_non_finite_number_is_refused_on_the_way_out(value: float) -> None:
    with pytest.raises(ProtocolError) as e:
        messaging.encode({"v": 1, "type": "stream_status", "position": value})
    assert e.value.code == "invalid_message"


def test_a_reader_that_stops_reading_does_not_block_the_sender() -> None:
    import threading

    gate = threading.Event()

    class Stalled(io.BytesIO):
        def write(self, data: bytes) -> int:  # type: ignore[override]
            gate.wait(5)
            return super().write(data)

    stream = Stalled()
    writer = messaging.BackgroundWriter(stream)
    for n in range(3):
        writer.send({"v": 1, "type": "x", "n": n})  # returns at once although nothing can be written
    assert stream.getvalue() == b""
    gate.set()
    writer.close()
    assert stream.getvalue() == b"".join(messaging.encode({"v": 1, "type": "x", "n": n}) for n in range(3))
