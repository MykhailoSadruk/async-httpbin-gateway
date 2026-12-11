from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse

from app.operations.registry import operation
from app.upstream import open_stream


@operation
class StreamOperation:
    method = "GET"
    path = "/stream/{n}"

    def as_route(self):
        async def route(n: int, request: Request) -> StreamingResponse:
            if n < 0 or n > request.app.state.settings.stream_max_bytes:
                raise HTTPException(status_code=422, detail="n out of range")
            upstream_response = await open_stream(
                request.app.state.http,
                f"/stream-bytes/{n}",
            )

            async def chunks():
                try:
                    async for chunk in upstream_response.aiter_bytes():
                        yield chunk
                finally:
                    await upstream_response.aclose()

            return StreamingResponse(
                chunks(),
                status_code=upstream_response.status_code,
                media_type="application/octet-stream",
            )

        return route
