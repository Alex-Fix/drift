from pathlib import Path

import pytest

from drift_host.protocol import ProtocolError, error, parse
from tests.conftest import FIXTURES, load


@pytest.mark.parametrize("path", sorted((FIXTURES / "valid").glob("*.json")), ids=lambda p: p.stem)
def test_valid_fixture_is_accepted_unchanged(path: Path) -> None:
    message = load(path)
    assert parse(message) == message


@pytest.mark.parametrize("path", sorted((FIXTURES / "invalid").glob("*.json")), ids=lambda p: p.stem)
def test_invalid_fixture_is_rejected_with_its_code(path: Path) -> None:
    expected = path.stem.split("--")[0]
    with pytest.raises(ProtocolError) as e:
        parse(load(path))
    assert e.value.code == expected


def test_boolean_is_not_a_number() -> None:
    with pytest.raises(ProtocolError):
        parse({"v": True, "type": "hello", "id": "1"})


def test_error_drops_an_id_that_is_not_a_valid_id() -> None:
    assert error("invalid_message", "x" * 65) == {"v": 1, "type": "error", "code": "invalid_message"}
    assert error("invalid_message", 7) == {"v": 1, "type": "error", "code": "invalid_message"}


def test_video_chunk_size_limit_is_two_mebibytes_decoded() -> None:
    import base64

    session = "0123456789abcdef0123456789abcdef"

    def video(size: int) -> dict[str, object]:
        data = base64.b64encode(bytes(size)).decode()
        return {"v": 1, "type": "video", "session": session, "ts": 0, "key": True, "data": data}

    parse(video(2 * 1024 * 1024))
    with pytest.raises(ProtocolError):
        parse(video(2 * 1024 * 1024 + 3))


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
def test_non_finite_numbers_are_rejected(value: float) -> None:
    message = {"v": 1, "type": "stream_status", "session": "0123456789abcdef0123456789abcdef", "state": "playing"}
    with pytest.raises(ProtocolError) as e:
        parse({**message, "position": value})
    assert e.value.code == "invalid_message"


def test_string_length_counts_utf16_code_units() -> None:
    def named(name: str) -> dict[str, object]:
        return {"v": 1, "type": "devices", "id": "1", "devices": [{"id": "a", "name": name}]}

    parse(named("\U0001f4fa" * 128))  # 256 UTF-16 units
    with pytest.raises(ProtocolError):
        parse(named("\U0001f4fa" * 129))
    with pytest.raises(ProtocolError):
        parse(named("a" * 255 + "\U0001f4fa"))
    parse(named("a" * 254 + "\U0001f4fa"))
    parse(named("\U0001f4fa" * 127 + "ab"))
