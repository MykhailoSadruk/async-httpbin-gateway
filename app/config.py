from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    upstream_base_url: str = Field(default="http://httpbin:80")
    port: int = Field(default=8000, ge=1, le=65535)
    upstream_timeout_connect: float = Field(default=3, gt=0)
    upstream_timeout_read: float = Field(default=10, gt=0)
    upstream_timeout_write: float = Field(default=10, gt=0)
    upstream_timeout_pool: float = Field(default=5, gt=0)
    stream_max_bytes: int = Field(default=10_485_760, ge=0)
    post_max_bytes: int = Field(default=1_048_576, gt=0)
    user_agent: str = Field(default="async-gateway")
