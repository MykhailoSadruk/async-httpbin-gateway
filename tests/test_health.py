import httpx
from httpx import ASGITransport

from app.config import Settings
from app.main import create_app


class RecordingTransport(httpx.AsyncBaseTransport):
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(500, text="upstream should not be called")


async def test_health_is_process_liveness() -> None:
    transport = RecordingTransport()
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
            response = await client.get("/health")
    finally:
        await upstream.aclose()

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert transport.requests == []
