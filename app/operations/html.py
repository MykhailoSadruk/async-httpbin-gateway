import re

from fastapi import Request
from fastapi.responses import HTMLResponse

from app.operations.registry import operation
from app.upstream import read_text

_SO = re.compile(r"\bso\b")


@operation
class HtmlOperation:
    method = "GET"
    path = "/html"

    def as_route(self):
        async def route(request: Request) -> HTMLResponse:
            page = await read_text(request.app.state.http, "/html")
            return HTMLResponse(_SO.sub("#so#", page), media_type="text/html; charset=utf-8")

        return route
