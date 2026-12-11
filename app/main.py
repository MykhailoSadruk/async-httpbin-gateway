from fastapi import FastAPI

from app.operations import load_operations
from app.operations.registry import operations


def create_app() -> FastAPI:
    load_operations()
    app = FastAPI()
    seen: set[tuple[str, str]] = set()
    for op in operations:
        key = (op.method, op.path)
        if key in seen:
            continue
        seen.add(key)
        app.add_api_route(op.path, op.as_route(), methods=[op.method])
    return app


app = create_app()
