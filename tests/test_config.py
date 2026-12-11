import httpx
import pytest
from pydantic import ValidationError

from app.client import build_client
from app.config import Settings
from app.main import create_app


async def test_passed_client_stays_on_state_and_lifespan_keeps_it_open() -> None:
    client = httpx.AsyncClient()
    app = create_app(settings=Settings(), upstream=client)
    assert app.state.http is client
    async with app.router.lifespan_context(app):
        assert app.state.http is client
        assert client.is_closed is False
    assert client.is_closed is False
    await client.aclose()


async def test_default_timeout_does_not_follow_redirects() -> None:
    client = build_client(Settings())
    try:
        assert client.timeout == httpx.Timeout(connect=3, read=10, write=10, pool=5)
        assert client.follow_redirects is False
    finally:
        await client.aclose()


@pytest.mark.parametrize(
    "env",
    [
        {"PORT": "0"},
        {"UPSTREAM_TIMEOUT_CONNECT": "0"},
        {"STREAM_MAX_BYTES": "-1"},
    ],
)
def test_invalid_environment_does_not_build_settings(
    monkeypatch: pytest.MonkeyPatch,
    env: dict[str, str],
) -> None:
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(ValidationError):
        Settings()
