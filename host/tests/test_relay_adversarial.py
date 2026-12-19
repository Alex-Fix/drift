import asyncio
import contextlib
import gc
import logging
from collections.abc import AsyncIterator

import pytest

from drift_host.relay import MAX_CONNECTIONS, LiveStream, Relay, Segment
from tests.test_relay import fetch, get, path_of


@pytest.fixture
async def relay() -> AsyncIterator[Relay]:
    stream = LiveStream()
    stream.add_init(0, b"INIT")
    stream.add(Segment(7, 2.0, b"SEG7"))
    server = Relay(stream, "127.0.0.1", "127.0.0.1")
    await server.start()
    yield server
    await server.stop()


async def test_a_non_ascii_token_gets_a_404_and_no_logged_traceback(
    relay: Relay, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.ERROR)
    reader, writer = await asyncio.open_connection("127.0.0.1", relay.port)
    writer.write(b"GET /caf\xc3\xa9/live.m3u8 HTTP/1.1\r\n\r\n")
    await writer.drain()
    raw = await asyncio.wait_for(reader.read(), 2)
    writer.close()
    await asyncio.sleep(0.05)
    assert raw.startswith(b"HTTP/1.1 404")
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


@pytest.mark.parametrize(
    "path",
    ["//live.m3u8", "/%2e%2e/x", "/./live.m3u8", "/x/live.m3u8%00", "/x/live.m3u8#a", "http://h/x/live.m3u8", "*"],
)
async def test_odd_paths_never_serve_anything(relay: Relay, path: str) -> None:
    assert (await fetch(relay.port, get(path)))[0] in (404, 405)


async def test_the_query_string_and_encoded_names_do_not_bypass_the_name_check(relay: Relay) -> None:
    ok = path_of(relay, "live.m3u8")
    assert (await fetch(relay.port, get(ok + "?x=1")))[0] == 200
    assert (await fetch(relay.port, get(path_of(relay, "live%2em3u8"))))[0] == 404
    assert (await fetch(relay.port, get(path_of(relay, "seg-7.m4s/"))))[0] == 404
    assert (await fetch(relay.port, get(path_of(relay, "seg-0000000007.m4s"))))[0] == 404  # not the listed name
    assert (await fetch(relay.port, get(path_of(relay, "seg-99999999999999999999.m4s"))))[0] == 404


async def test_a_huge_header_is_dropped_without_an_answer(relay: Relay) -> None:
    request = "GET /x HTTP/1.1\r\nX: " + "a" * 200_000 + "\r\n\r\n"
    assert (await fetch(relay.port, request))[0] == 0


async def test_a_header_just_over_the_limit_is_dropped(relay: Relay) -> None:
    request = f"GET {path_of(relay, 'live.m3u8')} HTTP/1.1\r\nX: " + "a" * 9000 + "\r\n\r\n"
    assert (await fetch(relay.port, request))[0] == 0


async def test_a_partial_request_times_out_and_frees_its_slot(relay: Relay, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("drift_host.relay.REQUEST_TIMEOUT", 0.2)
    conns = [await asyncio.open_connection("127.0.0.1", relay.port) for _ in range(MAX_CONNECTIONS)]
    for _, w in conns:
        w.write(b"GET /x HTT")  # never finished
        await w.drain()
    await asyncio.sleep(0.05)
    assert relay._connections == MAX_CONNECTIONS
    # the receiver is locked out until they time out ...
    assert (await fetch(relay.port, get(path_of(relay, "live.m3u8"))))[0] == 0
    await asyncio.sleep(0.4)
    # ... and then served again
    assert (await fetch(relay.port, get(path_of(relay, "live.m3u8"))))[0] == 200
    assert relay._connections == 0
    for _, w in conns:
        w.close()


async def test_a_trickling_request_is_cut_off_in_bounded_time(relay: Relay, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("drift_host.relay.REQUEST_TIMEOUT", 0.3)
    reader, writer = await asyncio.open_connection("127.0.0.1", relay.port)

    async def trickle() -> None:
        try:
            for _ in range(100):
                writer.write(b"X")
                await writer.drain()
                await asyncio.sleep(0.05)
        except ConnectionError:
            pass

    task = asyncio.create_task(trickle())
    with contextlib.suppress(ConnectionError):  # Windows reports the cut-off as a reset
        assert await asyncio.wait_for(reader.read(), 2) == b""
    await task
    writer.close()
    assert relay._connections == 0


async def test_pipelined_requests_get_one_answer_then_the_connection_closes(relay: Relay) -> None:
    one = get(path_of(relay, "live.m3u8"))
    reader, writer = await asyncio.open_connection("127.0.0.1", relay.port)
    writer.write((one + get(path_of(relay, "init-0.mp4"))).encode())
    await writer.drain()
    raw = await asyncio.wait_for(reader.read(), 2)
    writer.close()
    assert raw.count(b"HTTP/1.1") == 1 and b"INIT" not in raw


async def test_many_connections_never_exceed_the_limit_and_all_are_released(relay: Relay) -> None:
    results = await asyncio.gather(*(fetch(relay.port, get(path_of(relay, "live.m3u8"))) for _ in range(100)))
    assert all(status in (0, 200) for status, _, _ in results)
    assert any(status == 200 for status, _, _ in results)
    await asyncio.sleep(0.05)
    assert relay._connections == 0


async def test_a_client_that_never_reads_a_big_body_does_not_pin_a_slot_forever(
    relay: Relay, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("drift_host.relay.REQUEST_TIMEOUT", 0.1)  # the overall limit is 4x this
    relay._stream.add(Segment(8, 2.0, b"x" * 50_000_000))
    _, writer = await asyncio.open_connection("127.0.0.1", relay.port)
    writer.write(get(path_of(relay, "seg-8.m4s")).encode())
    await writer.drain()
    await asyncio.sleep(0.8)  # past the overall limit (socket buffers differ: Windows may take it all at once)
    assert relay._connections == 0
    writer.close()


async def test_a_wrong_token_is_not_answered_faster_than_a_right_prefix_would_be(relay: Relay) -> None:
    """Not a timing proof: only that a token sharing a long prefix with the real one is simply a 404."""
    token = relay.playlist_url.split("/")[3]
    assert (await fetch(relay.port, get(f"/{token[:-1]}X/live.m3u8")))[0] == 404
    assert (await fetch(relay.port, get(f"/{token}x/live.m3u8")))[0] == 404
    assert (await fetch(relay.port, get(f"/{token[:-1]}/live.m3u8")))[0] == 404


async def test_the_relay_releases_its_port_on_stop_and_stop_twice_is_fine() -> None:
    server = Relay(LiveStream(), "127.0.0.1", "127.0.0.1")
    await server.start()
    port = server.port
    await server.stop()
    await server.stop()
    with pytest.raises(OSError):
        await asyncio.open_connection("127.0.0.1", port)
    gc.collect()


async def test_stopping_with_a_hung_client_connected_returns_promptly(relay: Relay) -> None:
    _, writer = await asyncio.open_connection("127.0.0.1", relay.port)
    writer.write(b"GET /")
    await writer.drain()
    await asyncio.sleep(0.05)
    await asyncio.wait_for(relay.stop(), 2)
    writer.close()
