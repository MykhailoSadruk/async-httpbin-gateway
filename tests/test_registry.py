from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.main import create_app
from app.operations.registry import operation, operations


def _count(app: FastAPI, path: str) -> int:
    return sum(1 for route in app.routes if isinstance(route, APIRoute) and route.path == path)


def test_temporary_operation_registers_once_and_routes_do_not_duplicate() -> None:
    @operation
    class Temp:
        method = "GET"
        path = "/temp-registry"

        def as_route(self):
            async def handler() -> dict[str, bool]:
                return {"ok": True}

            return handler

    try:
        found = [item for item in operations if item.path == "/temp-registry"]
        assert len(found) == 1
        registered = len(operations)
        first = create_app()
        second = create_app()
        assert _count(first, "/temp-registry") == 1
        assert _count(second, "/temp-registry") == 1
        assert len([item for item in operations if item.path == "/temp-registry"]) == 1
        assert len(operations) == registered
    finally:
        operations[:] = [item for item in operations if item.path != "/temp-registry"]
