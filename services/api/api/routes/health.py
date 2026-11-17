"""헬스 체크: API가 떠 있는지와 DB·Redis·객체 저장소 연결을 함께 확인한다."""

from collections.abc import Callable

import httpx
import psycopg
import redis
from fastapi import APIRouter, Response, status

from common.settings import get_settings

router = APIRouter(tags=["health"])


def check_db() -> None:
    s = get_settings()
    with psycopg.connect(s.database_url, connect_timeout=max(1, int(s.health_timeout))) as conn:
        conn.execute("SELECT 1")


def check_redis() -> None:
    s = get_settings()
    client = redis.Redis.from_url(s.redis_url, socket_connect_timeout=s.health_timeout)
    try:
        client.ping()
    finally:
        client.close()


def check_storage() -> None:
    s = get_settings()
    r = httpx.get(f"{s.s3_endpoint.rstrip('/')}/minio/health/live", timeout=s.health_timeout)
    r.raise_for_status()


CHECKS: dict[str, Callable[[], None]] = {
    "db": check_db,
    "redis": check_redis,
    "storage": check_storage,
}


@router.get("/health")
def health(response: Response) -> dict:
    results: dict[str, str] = {}
    for name, check in CHECKS.items():
        try:
            check()
            results[name] = "ok"
        except Exception as exc:  # 어떤 연결 오류든 상태로만 보고한다
            results[name] = f"error: {type(exc).__name__}"
    ok = all(v == "ok" for v in results.values())
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if ok else "degraded", "checks": results}
