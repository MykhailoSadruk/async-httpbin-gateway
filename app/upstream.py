import httpx


async def read_json(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    *,
    params: list[tuple[str, str]] | None = None,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> object:
    response = await client.request(
        method,
        path,
        params=params,
        content=content,
        headers=headers,
    )
    return response.json()


async def read_text(client: httpx.AsyncClient, path: str) -> str:
    response = await client.get(path)
    return response.text


async def open_stream(client: httpx.AsyncClient, path: str) -> httpx.Response:
    request = client.build_request("GET", path)
    response = await client.send(request, stream=True)
    if response.status_code < 200 or response.status_code >= 300:
        status_code = response.status_code
        await response.aclose()
        return httpx.Response(status_code=status_code)
    return response
