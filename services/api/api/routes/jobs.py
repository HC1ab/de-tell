"""작업 상태 조회 (PRD 14.4절 GET /api/jobs/{id})."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from redis import Redis
from rq.exceptions import NoSuchJobError
from rq.job import Job, JobStatus

from api.deps import get_redis
from api.schemas import ErrorOut, JobOut, Progress
from common.errors import NotFound

router = APIRouter(tags=["jobs"])

_INTERNAL = ErrorOut(code="INTERNAL", message="작업 중 오류가 발생했습니다. 잠시 뒤 다시 시도해 주세요.")


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, redis: Redis = Depends(get_redis)) -> JobOut:
    try:
        job = Job.fetch(job_id, connection=redis)
    except NoSuchJobError as e:
        raise NotFound("작업") from e

    state = job.get_status(refresh=True)
    meta = job.get_meta(refresh=True)
    progress = Progress(**meta["progress"]) if meta.get("progress") else None
    out = JobOut(
        id=job.id,
        queue=job.origin,
        status=state.value,  # RQ 3: str(JobStatus.X)는 'JobStatus.X'라서 .value를 쓴다
        progress=progress,
        enqueued_at=job.enqueued_at,
        ended_at=job.ended_at,
    )
    if state == JobStatus.FINISHED:
        rv = job.return_value()
        out.result = rv if isinstance(rv, dict) else {"value": rv}
    elif state in (JobStatus.FAILED, JobStatus.STOPPED, JobStatus.CANCELED):
        # 작업이 남긴 사용자용 오류가 있으면 그대로, 없으면 내부 오류 (스택 트레이스는 내보내지 않는다)
        out.error = ErrorOut(**meta["error"]) if meta.get("error") else _INTERNAL
    return out
