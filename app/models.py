from pydantic import BaseModel, ConfigDict


class GetResult(BaseModel):
    model_config = ConfigDict(extra="allow")

    patched: bool
