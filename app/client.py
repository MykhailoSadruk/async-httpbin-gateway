import httpx

from app.config import Settings


def build_client(settings: Settings) -> httpx.AsyncClient:
    timeout = httpx.Timeout(
        connect=settings.upstream_timeout_connect,
        read=settings.upstream_timeout_read,
        write=settings.upstream_timeout_write,
        pool=settings.upstream_timeout_pool,
    )
    return httpx.AsyncClient(
        base_url=settings.upstream_base_url,
        timeout=timeout,
        follow_redirects=False,
        headers={"User-Agent": settings.user_agent},
    )
