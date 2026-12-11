import httpx
from httpx import ASGITransport

from app.config import Settings
from app.main import create_app
from app.operations.registry import operations

_URL = "http://httpbin/get?foo=bar"
_ORIGIN = "203.0.113.7"


class RecordingTransport(httpx.AsyncBaseTransport):
    def __init__(self, body: dict[str, object]) -> None:
        self.body = body
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        payload = dict(self.body)
        payload["headers"] = {
            "User-Agent": request.headers.get("user-agent"),
        }
        return httpx.Response(200, json=payload)


def _body(**extra: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "args": {},
        "url": _URL,
        "origin": _ORIGIN,
    }
    payload.update(extra)
    return payload


async def _get(
    body: dict[str, object],
    params: list[tuple[str, str]] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[httpx.Response, RecordingTransport]:
    transport = RecordingTransport(body)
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
            response = await client.get("/get", params=params, headers=headers)
    finally:
        await upstream.aclose()
    return response, transport


async def test_get_marks_the_payload_patched() -> None:
    response, transport = await _get(
        _body(args={"foo": "bar"}),
        params=[("foo", "bar")],
        headers={"X-Secret": "leak"},
    )
    body = response.json()
    sent = transport.requests[0]

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert body["patched"] is True
    assert body["args"]["foo"] == "bar"
    assert body["url"] == _URL
    assert body["origin"] == _ORIGIN
    assert list(sent.url.params.multi_items()) == [("foo", "bar")]
    assert sent.headers["user-agent"] == "async-gateway"
    assert "x-secret" not in sent.headers
    assert body["headers"]["User-Agent"] == "async-gateway"


async def test_repeated_query_keys_are_forwarded() -> None:
    _response, transport = await _get(
        _body(),
        params=[("foo", "bar"), ("foo", "baz")],
    )
    assert list(transport.requests[0].url.params.multi_items()) == [
        ("foo", "bar"),
        ("foo", "baz"),
    ]


async def test_get_without_query_is_patched() -> None:
    response, transport = await _get(_body())
    assert response.json()["patched"] is True
    assert list(transport.requests[0].url.params.multi_items()) == []


async def test_query_numbers_stay_strings() -> None:
    _response, transport = await _get(
        _body(),
        params=[("n", "01"), ("big", "9007199254740993")],
    )
    sent = list(transport.requests[0].url.params.multi_items())
    assert sent == [("n", "01"), ("big", "9007199254740993")]


async def test_second_get_does_not_change_the_operation() -> None:
    operation = next(item for item in operations if item.path == "/get")
    before = dict(operation.__dict__)
    transport = RecordingTransport(_body())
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
            first = await client.get("/get")
            second = await client.get("/get")
    finally:
        await upstream.aclose()

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["patched"] is True
    assert second.json()["patched"] is True
    assert dict(operation.__dict__) == before
    assert len(transport.requests) == 2
