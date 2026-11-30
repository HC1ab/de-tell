"""진단 실행·조회 (FR-04, FR-05, PRD 14.4절). 판정은 워커의 worker.tasks.diagnose_project가 한다."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Body, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.deps import get_db, get_queues
from api.schemas import DiagnoseRequest, DiagnosisOut, JobRef, SignalOut
from common.db import models as m
from common.errors import AppError, NotFound
from common.queue import DIAGNOSE_TIMEOUT_S, RESULT_TTL_S
from worker.signals.base import load_config

router = APIRouter(tags=["diagnosis"])


def _project(db: Session, project_id: uuid.UUID) -> m.Project:
    project = db.get(m.Project, project_id)
    if project is None:
        raise NotFound("프로젝트")
    return project


@router.post("/projects/{project_id}/diagnose", status_code=status.HTTP_202_ACCEPTED, response_model=JobRef)
def start_diagnosis(
    project_id: uuid.UUID,
    body: DiagnoseRequest = Body(default_factory=DiagnoseRequest),
    db: Session = Depends(get_db),
    queues=Depends(get_queues),
) -> JobRef:
    """진단 작업을 시작한다. 결과는 작업이 끝난 뒤 GET .../diagnosis로."""
    project = _project(db, project_id)
    if project.originals_purged_at is not None:  # restyles와 같은 규칙 (#21)
        raise AppError(410, "EXPIRED", "원본은 24시간 뒤 삭제됩니다. 다시 수집해 주세요.")
    desktop = db.scalar(
        select(m.Snapshot.id)
        .where(m.Snapshot.project_id == project_id, m.Snapshot.viewport == "desktop")
        .limit(1)
    )
    if desktop is None:
        raise AppError(409, "NOT_COLLECTED", "수집된 페이지가 없습니다. 수집 작업이 끝난 뒤 진단해 주세요.")

    job = queues("diagnose").enqueue(
        "worker.tasks.diagnose_project",
        str(project_id),
        body.locked,
        job_timeout=DIAGNOSE_TIMEOUT_S,
        result_ttl=RESULT_TTL_S,
        failure_ttl=RESULT_TTL_S,
        meta={"project_id": str(project_id)},
    )
    return JobRef(id=job.id, status=job.get_status().value, url=f"/api/jobs/{job.id}")


@router.get("/projects/{project_id}/diagnosis", response_model=DiagnosisOut)
def get_diagnosis(project_id: uuid.UUID, db: Session = Depends(get_db)) -> DiagnosisOut:
    """가장 최근 진단. 신호마다 점수·근거 선택자·출처·수정 계획 한 줄·대상 요소 수."""
    _project(db, project_id)
    row = db.scalars(
        select(m.Diagnosis)
        .where(m.Diagnosis.project_id == project_id)
        .order_by(m.Diagnosis.created_at.desc())
        .limit(1)
    ).first()
    if row is None:
        raise NotFound("진단 결과")
    specs = load_config()["signals"]
    return DiagnosisOut(
        id=row.id,
        project_id=row.project_id,
        snapshot_id=row.snapshot_id,
        created_at=row.created_at,
        total_score=row.total_score,
        removable_score=row.removable_score,
        pattern_count=row.pattern_count,
        pattern_level=row.pattern_level,
        verdict=row.verdict,
        signals=[
            SignalOut(**s.model_dump(), fix=specs.get(s.id, {}).get("fix", ""), target_count=len(s.selectors))
            for s in row.signals
        ],
    )
