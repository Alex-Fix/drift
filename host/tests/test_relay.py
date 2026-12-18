import asyncio
from collections.abc import AsyncIterator

import pytest

from drift_host.relay import WINDOW, LiveStream, Relay, Segment, local_address_facing


async def fetch(port: int, request: str) -> tuple[int, dict[str, str], bytes]:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(request.encode())
    await writer.drain()
    try:
        raw = await asyncio.wait_for(reader.read(), 2)
    except ConnectionError:  # the relay closed without an answer
        raw = b""
    writer.close()
    if not raw:
        return 0, {}, b""
    head, _, body = raw.partition(b"\r\n\r\n")
    lines = head.decode().split("\r\n")
    headers = dict(line.split(": ", 1) for line in lines[1:])
    return int(lines[0].split(" ")[1]), headers, body


def get(path: str, method: str = "GET") -> str:
    return f"{method} {path} HTTP/1.1\r\nHost: x\r\n\r\n"


@pytest.fixture
async def relay() -> AsyncIterator[Relay]:
    stream = LiveStream()
    stream.add_init(0, b"INIT")
    stream.add(Segment(7, 2.0, b"SEG7"))
    stream.add(Segment(8, 2.5, b"SEG8"))
    server = Relay(stream, "127.0.0.1", "127.0.0.1")
    await server.start()
    yield server
    await server.stop()


def path_of(relay: Relay, name: str) -> str:
    return relay.playlist_url.rsplit("/", 1)[0].split(f":{relay.port}", 1)[1] + "/" + name


async def test_the_receiver_gets_the_playlist_init_and_segments(relay: Relay) -> None:
    status, headers, body = await fetch(relay.port, get(path_of(relay, "live.m3u8")))
    assert status == 200
    assert headers["Content-Type"] == "application/vnd.apple.mpegurl"
    assert headers["Access-Control-Allow-Origin"] == "*"  # the Cast receiver is a web page on another origin
    text = body.decode()
    assert "#EXT-X-MEDIA-SEQUENCE:7" in text and "#EXT-X-TARGETDURATION:3" in text
    assert '#EXT-X-MAP:URI="init-0.mp4"' in text and "seg-7.m4s" in text and "seg-8.m4s" in text
    assert "#EXT-X-ENDLIST" not in text  # live
    assert (await fetch(relay.port, get(path_of(relay, "init-0.mp4"))))[2] == b"INIT"
    assert (await fetch(relay.port, get(path_of(relay, "seg-8.m4s"))))[2] == b"SEG8"


async def test_head_returns_headers_without_a_body(relay: Relay) -> None:
    status, headers, body = await fetch(relay.port, get(path_of(relay, "seg-7.m4s"), "HEAD"))
    assert (status, headers["Content-Length"], body) == (200, "4", b"")


@pytest.mark.parametrize("path", ["/wrong-token/live.m3u8", "/", "/x", "/../etc/passwd", "/a/b/c"])
async def test_other_paths_are_not_found(relay: Relay, path: str) -> None:
    assert (await fetch(relay.port, get(path)))[0] == 404


async def test_unknown_names_under_the_token_are_not_found(relay: Relay) -> None:
    for name in ("seg-9.m4s", "seg-1.m4s.bak", "..", "other.txt", "seg-x.m4s"):
        assert (await fetch(relay.port, get(path_of(relay, name))))[0] == 404


async def test_only_get_and_head_are_served(relay: Relay) -> None:
    assert (await fetch(relay.port, get(path_of(relay, "live.m3u8"), "POST")))[0] == 405
    assert (await fetch(relay.port, "garbage\r\n\r\n"))[0] == 405


async def test_anyone_but_the_receiver_gets_no_answer() -> None:
    stream = LiveStream()
    server = Relay(stream, "127.0.0.1", "192.0.2.1")  # the receiver is somewhere else
    await server.start()
    try:
        status, _, _ = await fetch(server.port, get(f"/{server._token}/live.m3u8"))
        assert status == 0
    finally:
        await server.stop()


def test_the_window_keeps_the_last_segments() -> None:
    stream = LiveStream()
    for n in range(WINDOW + 3):
        stream.add(Segment(n, 2.0, b"x"))
    assert stream.segments == WINDOW
    assert f"#EXT-X-MEDIA-SEQUENCE:{3}" in stream.playlist().decode()
    assert stream.get("seg-0.m4s") is None and stream.get("seg-3.m4s") is not None


def test_there_is_no_init_until_the_first_keyframe() -> None:
    assert LiveStream().get("init-0.mp4") is None


def test_the_local_address_facing_a_host_is_an_ipv4_address() -> None:
    assert local_address_facing("127.0.0.1") == "127.0.0.1"


def test_a_new_decoder_setup_starts_a_new_epoch_with_a_discontinuity() -> None:
    stream = LiveStream()
    stream.add_init(0, b"A")
    stream.add_init(1, b"B")
    stream.add(Segment(0, 2.0, b"a", epoch=0))
    stream.add(Segment(1, 2.0, b"b", epoch=1))
    lines = stream.playlist().decode().splitlines()
    assert lines.index("#EXT-X-DISCONTINUITY") > lines.index('#EXT-X-MAP:URI="init-0.mp4"')
    assert lines.count('#EXT-X-MAP:URI="init-1.mp4"') == 1
    assert stream.get("init-1.mp4") == (b"B", "video/mp4")


def test_an_old_epoch_is_forgotten_once_its_segments_slide_out() -> None:
    stream = LiveStream()
    stream.add_init(0, b"A")
    stream.add_init(1, b"B")
    stream.add(Segment(0, 2.0, b"a", epoch=0))
    for n in range(1, WINDOW + 2):
        stream.add(Segment(n, 2.0, b"b", epoch=1))
    assert stream.get("init-0.mp4") is None and stream.get("init-1.mp4") is not None
    assert "#EXT-X-DISCONTINUITY-SEQUENCE:1" in stream.playlist().decode()
