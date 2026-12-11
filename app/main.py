from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app.client import build_client
from app.config import Settings
from app.operations import load_operations
from app.operations.registry import operations


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if app.state.http is None:
        app.state.http = build_client(app.state.settings)
        app.state.owns_http = True
    yield
    if app.state.owns_http and app.state.http is not None:
        await app.state.http.aclose()


def create_app(
    settings: Settings | None = None,
    upstream: httpx.AsyncClient | None = None,
) -> FastAPI:
    settings = settings or Settings()
    load_operations()
    app = FastAPI(lifespan=lifespan)
    app.state.settings = settings
    app.state.http = upstream
    app.state.owns_http = upstream is None
    seen: set[tuple[str, str]] = set()
    for op in operations:
        key = (op.method, op.path)
        if key in seen:
            continue
        seen.add(key)
        app.add_api_route(op.path, op.as_route(), methods=[op.method])
    return app


app = create_app()
