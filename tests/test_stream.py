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
