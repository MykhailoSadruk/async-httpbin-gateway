from typing import Literal

from pydantic import BaseModel, ConfigDict

type JsonValue = dict[str, JsonValue] | list[JsonValue] | str | bool | int | float | None


class GetResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    patched: bool


class PostResult(BaseModel):
    form: JsonValue
    origin: str


class HealthStatus(BaseModel):
    status: Literal["ok"]
