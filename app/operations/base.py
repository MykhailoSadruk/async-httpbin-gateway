from collections.abc import Callable
from typing import Protocol


class Operation(Protocol):
    method: str
    path: str

    def as_route(self) -> Callable[..., object]: ...
