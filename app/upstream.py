import httpx
from fastapi import HTTPException

from app.errors import exception_to_http, map_status


def _raise_for_transport(exc: httpx.HTTPError) -> None:
    mapped = exception_to_http(exc)
    if mapped is None:
        raise exc
    raise mapped from exc


def _raise_for_status(status_code: int) -> None:
    failure = map_status(status_code)
    if failure is None:
        return
    status, detail = failure
    raise HTTPException(status_code=status, detail=detail)


async def read_json(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    *,
    params: list[tuple[str, str]] | None = None,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> object:
    try:
        response = await client.request(
            method,
            path,
            params=params,
            content=content,
            headers=headers,
        )
    except httpx.HTTPError as exc:
        _raise_for_transport(exc)
    _raise_for_status(response.status_code)
    return response.json()


async def read_text(client: httpx.AsyncClient, path: str) -> str:
    try:
        response = await client.get(path)
    except httpx.HTTPError as exc:
        _raise_for_transport(exc)
    _raise_for_status(response.status_code)
    return response.text


async def open_stream(client: httpx.AsyncClient, path: str) -> httpx.Response:
    try:
        request = client.build_request("GET", path)
        response = await client.send(request, stream=True)
    except httpx.HTTPError as exc:
        _raise_for_transport(exc)
    failure = map_status(response.status_code)
    if failure is None:
        return response
    await response.aclose()
    status, _detail = failure
    return httpx.Response(status_code=status)
