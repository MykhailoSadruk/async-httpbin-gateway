import json

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from app.models import PostResult
from app.operations.registry import operation
from app.upstream import read_json


@operation
class PostOperation:
    method = "POST"
    path = "/post"

    def as_route(self):
        async def route(request: Request) -> JSONResponse:
            payload = await request.body()
            if len(payload) > request.app.state.settings.post_max_bytes:
                raise HTTPException(status_code=413, detail="payload too large")
            try:
                form = json.loads(payload)
            except json.JSONDecodeError:
                raise HTTPException(status_code=422, detail="invalid json") from None
            upstream = await read_json(
                request.app.state.http,
                "POST",
                "/post",
                content=payload,
                headers={"Content-Type": "application/json"},
            )
            result = PostResult(form=form, origin=upstream["origin"])
            return JSONResponse(result.model_dump())

        return route
