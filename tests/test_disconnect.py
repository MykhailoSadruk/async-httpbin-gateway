import asyncio
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.config import Settings
from app.main import create_app


class _HangingBytes(httpx.AsyncByteStream):
    def __init__(self, closed: asyncio.Event) -> None:
        self._closed = closed

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b"hello"
        await asyncio.Event().wait()

    async def aclose(self) -> None:
        self._closed.set()


class _HangingTransport(httpx.AsyncBaseTransport):
    def __init__(self, closed: asyncio.Event) -> None:
        self._closed = closed

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=_HangingBytes(self._closed))


class _StreamingASGITransport(httpx.AsyncBaseTransport):
    def __init__(self, app: Any) -> None:
        self._app = app

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body_queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        started = asyncio.Event()
        finished = asyncio.Event()
        status_code = 200
        raw_headers: list[tuple[bytes, bytes]] = []
        request_sent = False

        async def receive() -> dict[str, object]:
            nonlocal request_sent
            if request_sent:
                await finished.wait()
                return {"type": "http.disconnect"}
            request_sent = True
            return {"type": "http.request", "body": b"", "more_body": False}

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

        headers = {key.decode("latin-1"): value.decode("latin-1") for key, value in raw_headers}
        return httpx.Response(status_code, headers=headers, stream=_QueueStream(chunks()))


class _QueueStream(httpx.AsyncByteStream):
    def __init__(self, chunks: AsyncIterator[bytes]) -> None:
        self._chunks = chunks

    async def __aiter__(self) -> AsyncIterator[bytes]:
        async for chunk in self._chunks:
            yield chunk

    async def aclose(self) -> None:
        await self._chunks.aclose()


async def test_client_disconnect_closes_the_upstream_stream() -> None:
    closed = asyncio.Event()
    settings = Settings()
    upstream = httpx.AsyncClient(
        transport=_HangingTransport(closed),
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
            async with client.stream("GET", "/stream/5") as response:
                chunk = await asyncio.wait_for(response.aiter_bytes().__anext__(), timeout=1)
                assert chunk == b"hello"
        await asyncio.wait_for(closed.wait(), timeout=1)
    finally:
        await upstream.aclose()
