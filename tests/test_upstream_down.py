import logging

import httpx
import pytest
from httpx import ASGITransport

from app.config import Settings
from app.main import create_app


class ScriptedTransport(httpx.AsyncBaseTransport):
    def __init__(self, outcome: httpx.Response | Exception) -> None:
        self.outcome = outcome

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


async def _request(method: str, path: str, outcome: httpx.Response | Exception) -> httpx.Response:
    settings = Settings()
    upstream = httpx.AsyncClient(
        transport=ScriptedTransport(outcome),
        base_url=settings.upstream_base_url,
        headers={"User-Agent": settings.user_agent},
        follow_redirects=False,
    )
    app = create_app(settings=settings, upstream=upstream)
    content = b'{"a": 1}' if method == "POST" else None
    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            return await client.request(method, path, content=content)
    finally:
        await upstream.aclose()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/get"),
        ("POST", "/post"),
        ("GET", "/html"),
        ("GET", "/stream/8"),
    ],
)
async def test_connect_error_is_502(method: str, path: str) -> None:
    response = await _request(method, path, httpx.ConnectError("secret-connect"))
    assert response.status_code == 502
    assert response.json()["detail"] == "upstream unavailable"
    assert "secret-connect" not in response.text


async def test_read_timeout_is_504(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="app.upstream")
    response = await _request("GET", "/get", httpx.ReadTimeout("secret-timeout"))
    assert response.status_code == 504
    assert response.json()["detail"] == "upstream timeout"
    assert "ReadTimeout" in caplog.text
    assert "504" in caplog.text
    assert "secret-timeout" not in caplog.text


async def test_upstream_500_on_post_is_502_without_the_body() -> None:
    response = await _request(
        "POST",
        "/post",
        httpx.Response(500, text="secret upstream boom"),
    )
    assert response.status_code == 502
    assert response.json()["detail"] == "upstream error"
    assert "secret upstream boom" not in response.text


async def test_upstream_404_on_html_keeps_the_status() -> None:
    response = await _request(
        "GET",
        "/html",
        httpx.Response(404, text="secret missing page"),
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "upstream rejected the request"
    assert "secret missing page" not in response.text


async def test_upstream_500_on_stream_is_502_with_an_empty_body() -> None:
    response = await _request(
        "GET",
        "/stream/8",
        httpx.Response(500, content=b"secret-bytes"),
    )
    assert response.status_code == 502
    assert response.content == b""
