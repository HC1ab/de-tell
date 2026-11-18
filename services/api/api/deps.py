"""라우트 의존성. 테스트는 app.dependency_overrides로 바꿔 끼운다."""

from __future__ import annotations

from redis import Redis
from rq import Queue

from common.db.session import get_db
from common.queue import get_queue, redis_conn


def get_redis() -> Redis:
    return redis_conn()


def get_queues():
    """큐 이름 → Queue. 테스트에서는 동기 실행 큐로 바꾼다."""

    def pick(name: str) -> Queue:
        return get_queue(name)

    return pick


__all__ = ["get_db", "get_queues", "get_redis"]
