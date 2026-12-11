from app.models import HealthStatus
from app.operations.registry import operation


@operation
class HealthOperation:
    method = "GET"
    path = "/health"

    def as_route(self):
        async def route() -> HealthStatus:
            return HealthStatus(status="ok")

        return route
