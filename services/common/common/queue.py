"""RQ 작업 큐 (#7). 진단·생성은 오래 걸리므로 API는 작업만 넣고 바로 응답한다.

    q = get_queue("collect")
    job = q.enqueue("worker.tasks.collect_project", str(project.id), job_timeout=COLLECT_TIMEOUT_S)

워커는 `rq worker collect diagnose restyle`로 띄운다 (docker-compose의 worker 서비스).
작업 안에서 진행률은 report_progress(), 실패 이유는 report_error()로 남기면 GET /api/jobs/{id}에 그대로 나온다.
"""

from __future__ import annotations

from functools import cache

from redis import Redis
from rq import Queue, get_current_job

from common.settings import get_settings

QUEUES = ("collect", "diagnose", "restyle")

COLLECT_TIMEOUT_S = 120  # 수집 60초(FR-01) + 저장
DIAGNOSE_TIMEOUT_S = 90  # 진단 60초 이내(#13) + 여유
RESULT_TTL_S = 24 * 3600  # 작업 결과·실패 정보 보관 (원본 보관 기간과 같게)


@cache
def redis_conn(url: str | None = None) -> Redis:
    return Redis.from_url(url or get_settings().redis_url)


def get_queue(name: str = "collect", connection: Redis | None = None) -> Queue:
    if name not in QUEUES:
        raise ValueError(f"알 수 없는 큐: {name}")
    return Queue(name, connection=connection or redis_conn())


def report_progress(step: str, percent: int) -> None:
    """작업 안에서 호출. 화면 진행률 표시용."""
    job = get_current_job()
    if job is not None:
        job.meta["progress"] = {"step": step, "percent": max(0, min(100, percent))}
        job.save_meta()


def report_error(code: str, message: str, hint: str | None = None) -> None:
    """작업이 실패하기 직전에 호출. 사용자에게 보여 줄 오류를 남긴다 (예외는 다시 던진다)."""
    job = get_current_job()
    if job is not None:
        job.meta["error"] = {"code": code, "message": message, "hint": hint}
        job.save_meta()
