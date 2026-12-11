import asyncio
from collections.abc import AsyncIterator
from typing import Any

import httpx
from httpx import ASGITransport

from app.config import Settings
from app.main import create_app
from app.operations.registry import operations


class RecordingTransport(httpx.AsyncBaseTransport):
    def __init__(self, bodies: list[bytes]) -> None:
        self.bodies = bodies
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        index = len(self.requests)
        self.requests.append(request)
        payload = self.bodies[min(index, len(self.bodies) - 1)]
        return httpx.Response(200, content=payload)


async def _get(
    path: str,
    *,
    bodies: list[bytes] | None = None,
    stream_max_bytes: int | None = None,
) -> tuple[httpx.Response, RecordingTransport]:
    transport = RecordingTransport(bodies or [b"abcdef"])
    settings = (
        Settings()
        if stream_max_bytes is None
        else Settings(stream_max_bytes=stream_max_bytes)
    )
    upstream = httpx.AsyncClient(
        transport=transport,
        base_url=settings.upstream_base_url,
        headers={"User-Agent": settings.user_agent},
        follow_redirects=False,
    )
    app = create_app(settings=settings, upstream=upstream)
    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get(path)
    finally:
        await upstream.aclose()
    return response, transport


async def test_stream_body_matches_the_mock() -> None:
    response, transport = await _get("/stream/8", bodies=[b"abcdef"])
    assert response.status_code == 200
    assert response.content == b"abcdef"
    assert response.headers["content-type"] == "application/octet-stream"
    assert "content-length" not in response.headers
    assert transport.requests[0].url.path == "/stream-bytes/8"


async def test_stream_zero_reaches_upstream() -> None:
    response, transport = await _get("/stream/0", bodies=[b""])
    assert response.status_code == 200
    assert response.content == b""
    assert transport.requests[0].url.path == "/stream-bytes/0"


async def test_stream_above_the_ceiling_is_422() -> None:
    response, transport = await _get("/stream/5", stream_max_bytes=4)
    assert response.status_code == 422
    assert response.json()["detail"] == "n out of range"
    assert transport.requests == []


async def test_negative_stream_length_is_422() -> None:
    response, transport = await _get("/stream/-1")
    assert response.status_code == 422
    assert transport.requests == []


async def test_repeated_stream_calls_upstream_again() -> None:
    operation = next(item for item in operations if item.path == "/stream/{n}")
    before = dict(operation.__dict__)
    transport = RecordingTransport([b"aaaa", b"bbbb"])
    settings = Settings()
    upstream = httpx.AsyncClient(
        transport=transport,
        base_url=settings.upstream_base_url,
        headers={"User-Agent": settings.user_agent},
    )
    app = create_app(settings=settings, upstream=upstream)
    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            first = await client.get("/stream/4")
            second = await client.get("/stream/4")
    finally:
        await upstream.aclose()

    assert first.content == b"aaaa"
    assert second.content == b"bbbb"
    assert len(transport.requests) == 2
    assert dict(operation.__dict__) == before


class _PacedBytes(httpx.AsyncByteStream):
    def __init__(self, first_sent: asyncio.Event, release: asyncio.Event) -> None:
        self._first_sent = first_sent
        self._release = release

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b"AAAA"
        self._first_sent.set()
        await self._release.wait()
        yield b"BBBB"

    async def aclose(self) -> None:
        return None


class _StreamingASGITransport(httpx.AsyncBaseTransport):
    def __init__(self, app: Any) -> None:
        self._app = app

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body_queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        started = asyncio.Event()
        finished = asyncio.Event()
        status_code = 200
        raw_headers: list[tuple[bytes, bytes]] = []
        request_stream = request.stream.__aiter__()
        request_complete = False

        async def receive() -> dict[str, object]:
            nonlocal request_complete
            if request_complete:
                await finished.wait()
                return {"type": "http.disconnect"}
            try:
                body = await request_stream.__anext__()
            except StopAsyncIteration:
                request_complete = True
                return {"type": "http.request", "body": b"", "more_body": False}
            return {"type": "http.request", "body": body, "more_body": True}

        async def send(message: dict[str, Any]) -> None:
            nonlocal status_code, raw_headers
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                raw_headers = list(message.get("headers", []))
                started.set()
                return
            body = message.get("body", b"")
            if isinstance(body, bytes) and body:
                await body_queue.put(body)
            if not message.get("more_body", False):
                finished.set()
                await body_queue.put(None)

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": request.method,
            "headers": [(key.lower(), value) for key, value in request.headers.raw],
            "scheme": request.url.scheme,
            "path": request.url.path,
            "raw_path": request.url.raw_path.split(b"?")[0],
            "query_string": request.url.query,
            "server": (request.url.host, request.url.port or 80),
            "client": ("127.0.0.1", 123),
            "root_path": "",
        }
        app_task = asyncio.create_task(self._app(scope, receive, send))
        try:
            await asyncio.wait_for(started.wait(), timeout=1)
        except TimeoutError:
            app_task.cancel()
            raise

        async def chunks() -> AsyncIterator[bytes]:
            try:
                while True:
                    chunk = await body_queue.get()
                    if chunk is None:
                        break
                    yield chunk
            finally:
                if not app_task.done():
                    app_task.cancel()
                await asyncio.gather(app_task, return_exceptions=True)

        header_map = {key.decode("latin-1"): value.decode("latin-1") for key, value in raw_headers}
        return httpx.Response(status_code, headers=header_map, stream=_QueueStream(chunks()))


class _QueueStream(httpx.AsyncByteStream):
    def __init__(self, chunks: AsyncIterator[bytes]) -> None:
        self._chunks = chunks

    async def __aiter__(self) -> AsyncIterator[bytes]:
        async for chunk in self._chunks:
            yield chunk

    async def aclose(self) -> None:
        await self._chunks.aclose()


class _PacedTransport(httpx.AsyncBaseTransport):
    def __init__(self, first_sent: asyncio.Event, release: asyncio.Event) -> None:
        self._first_sent = first_sent
        self._release = release

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=_PacedBytes(self._first_sent, self._release))


async def test_first_chunk_arrives_before_upstream_finishes() -> None:
    first_sent = asyncio.Event()
    release = asyncio.Event()
    settings = Settings()
    upstream = httpx.AsyncClient(
        transport=_PacedTransport(first_sent, release),
        base_url=settings.upstream_base_url,
        headers={"User-Agent": settings.user_agent},
        follow_redirects=False,
    )
    app = create_app(settings=settings, upstream=upstream)
    try:
        async with httpx.AsyncClient(
            transport=_StreamingASGITransport(app),
            base_url="http://test",
        ) as client:
            async with client.stream("GET", "/stream/8") as response:
                chunks = response.aiter_bytes()
                first = await asyncio.wait_for(chunks.__anext__(), timeout=1)
                assert first == b"AAAA"
                assert first_sent.is_set()
                assert release.is_set() is False
                release.set()
                second = await asyncio.wait_for(chunks.__anext__(), timeout=1)
                assert second == b"BBBB"
    finally:
        release.set()
        await upstream.aclose()
