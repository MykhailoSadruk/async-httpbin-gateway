from fastapi import Request
from fastapi.responses import JSONResponse

from app.models import GetResult
from app.operations.registry import operation
from app.upstream import read_json


@operation
class GetOperation:
    method = "GET"
    path = "/get"

    def as_route(self):
        async def route(request: Request) -> JSONResponse:
            params = list(request.query_params.multi_items())
            received = await read_json(
                request.app.state.http,
                "GET",
                "/get",
                params=params,
            )
            payload = {**received, "patched": True}
            result = GetResult.model_validate(payload)
            return JSONResponse(result.model_dump())

        return route
