import httpx
from httpx import ASGITransport

from app.config import Settings
from app.main import create_app
from app.operations.registry import operations

_ORIGIN = "203.0.113.7"


class RecordingTransport(httpx.AsyncBaseTransport):
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(
            200,
            json={
                "json": {"ignored": True},
                "form": {},
                "origin": _ORIGIN,
                "url": "http://httpbin/post",
            },
        )


async def _post(
    body: bytes,
    *,
    post_max_bytes: int | None = None,
    headers: dict[str, str] | None = None,
    times: int = 1,
) -> tuple[httpx.Response, RecordingTransport]:
    transport = RecordingTransport()
    settings = Settings() if post_max_bytes is None else Settings(post_max_bytes=post_max_bytes)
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
            response = await client.post("/post", content=body, headers=headers)
            for _ in range(times - 1):
                response = await client.post("/post", content=body, headers=headers)
    finally:
        await upstream.aclose()
    return response, transport


async def test_post_returns_form_and_origin() -> None:
    body = b'{"foo": "bar"}'
    response, transport = await _post(
        body,
        headers={"content-type": "text/plain", "X-Secret": "leak"},
    )
    sent = transport.requests[0]
    payload = response.json()

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert set(payload) == {"form", "origin"}
    assert payload["form"] == {"foo": "bar"}
    assert payload["origin"] == _ORIGIN
    assert sent.content == body
    assert sent.headers["content-type"] == "application/json"
    assert sent.headers["user-agent"] == "async-gateway"
    assert "x-secret" not in sent.headers


async def test_post_array_form_keeps_ints() -> None:
    response, _transport = await _post(b"[1, 2]")
    form = response.json()["form"]
    assert form == [1, 2]
    assert type(form[0]) is int
    assert type(form[1]) is int


async def test_broken_json_is_422_before_upstream() -> None:
    response, transport = await _post(b"{")
    assert response.status_code == 422
    assert response.json() == {"detail": "invalid json"}
    assert transport.requests == []


async def test_empty_body_is_422_before_upstream() -> None:
    response, transport = await _post(b"")
    assert response.status_code == 422
    assert response.json() == {"detail": "invalid json"}
    assert transport.requests == []


async def test_large_int_is_forwarded_as_the_same_bytes() -> None:
    body = b'{"n": 9007199254740993}'
    response, transport = await _post(body)
    number = response.json()["form"]["n"]
    assert transport.requests[0].content == body
    assert number == 9007199254740993
    assert type(number) is int


async def test_bool_and_float_keep_their_json_types() -> None:
    response, _transport = await _post(b'{"ok": true, "n": 1, "x": 1.5}')
    form = response.json()["form"]
    assert form["ok"] is True
    assert type(form["ok"]) is bool
    assert type(form["n"]) is int
    assert type(form["x"]) is float


async def test_body_over_the_limit_is_413_before_upstream() -> None:
    response, transport = await _post(b'{"foo": "bar"}', post_max_bytes=4)
    assert response.status_code == 413
    assert response.json()["detail"] == "payload too large"
    assert transport.requests == []


async def test_repeated_post_is_not_deduplicated() -> None:
    operation = next(item for item in operations if item.path == "/post")
    before = dict(operation.__dict__)
    body = b'{"foo": "bar"}'
    _response, transport = await _post(body, times=2)
    assert len(transport.requests) == 2
    assert transport.requests[0].content == body
    assert transport.requests[1].content == body
    assert dict(operation.__dict__) == before
