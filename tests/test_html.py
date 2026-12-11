import httpx
from httpx import ASGITransport

from app.config import Settings
from app.main import create_app
from app.operations.registry import operations

_PAGE = "so say so also sonnet So"
_REWRITTEN = "#so# say #so# also sonnet So"


class RecordingTransport(httpx.AsyncBaseTransport):
    def __init__(self, text: str) -> None:
        self.text = text
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(
            200,
            text=self.text,
            headers={"content-encoding": "identity", "content-length": "999"},
        )


async def _get_html(*, times: int = 1) -> tuple[httpx.Response, RecordingTransport]:
    transport = RecordingTransport(_PAGE)
    settings = Settings()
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
            response = await client.get("/html")
            for _ in range(times - 1):
                response = await client.get("/html")
    finally:
        await upstream.aclose()
    return response, transport


async def test_html_replaces_only_the_whole_word_so() -> None:
    response, transport = await _get_html()
    content_type = response.headers["content-type"]

    assert response.status_code == 200
    assert response.text == _REWRITTEN
    assert "text/html" in content_type
    assert "charset=utf-8" in content_type
    assert response.headers.get("content-encoding") is None
    assert response.headers["content-length"] == str(len(_REWRITTEN.encode()))
    assert transport.requests[0].url.path == "/html"


async def test_second_html_get_does_not_change_the_operation() -> None:
    operation = next(item for item in operations if item.path == "/html")
    before = dict(operation.__dict__)
    response, transport = await _get_html(times=2)

    assert response.text == _REWRITTEN
    assert len(transport.requests) == 2
    assert dict(operation.__dict__) == before
