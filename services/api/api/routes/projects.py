"""프로젝트 생성·조회와 원본 파일 (FR-01). zip 업로드(FR-02)는 #9에서 이 라우터에 추가한다."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.deps import get_db, get_queues
from api.schemas import JobRef, ProjectCreate, ProjectCreated, ProjectOut, SnapshotFiles, SnapshotOut
from common import storage
from common.db import models as m
from common.errors import AppError, NotFound
from common.queue import COLLECT_TIMEOUT_S, RESULT_TTL_S
from worker.collector.urls import CollectError, validate_url

router = APIRouter(tags=["projects"])

_FILE_KINDS = {
    "screenshot": ("screenshot_path", "image/png"),
    "dom": ("dom_path", "text/html; charset=utf-8"),
    "styles": ("styles_path", "application/json"),
}


def _snapshot_out(s: m.Snapshot) -> SnapshotOut:
    base = f"/api/snapshots/{s.id}"
    return SnapshotOut(
        id=s.id,
        viewport=s.viewport,
        final_url=s.final_url,
        http_status=s.http_status,
        created_at=s.created_at,
        expires_at=s.expires_at,
        files=SnapshotFiles(screenshot=f"{base}/screenshot", dom=f"{base}/dom", styles=f"{base}/styles"),
    )


def _project_out(p: m.Project, snapshots: list[m.Snapshot]) -> ProjectOut:
    return ProjectOut(
        id=p.id,
        source_type=p.source_type,
        source_url=p.source_url,
        created_at=p.created_at,
        snapshots=[_snapshot_out(s) for s in snapshots],
    )


@router.post("/projects", status_code=status.HTTP_202_ACCEPTED, response_model=ProjectCreated)
def create_project(
    body: ProjectCreate, db: Session = Depends(get_db), queues=Depends(get_queues)
) -> ProjectCreated:
    """URL로 프로젝트를 만들고 수집 작업을 시작한다. 진행 상황은 job.url로 조회."""
    try:
        url = validate_url(body.url)
    except CollectError as e:  # 주소가 잘못됐으면 작업을 넣기 전에 바로 알려 준다
        raise AppError(400, e.code, e.message, e.hint) from e

    project = m.Project(source_type="url", source_url=url)
    db.add(project)
    db.commit()  # 워커가 바로 읽을 수 있게 작업을 넣기 전에 커밋

    job = queues("collect").enqueue(
        "worker.tasks.collect_project",
        str(project.id),
        job_timeout=COLLECT_TIMEOUT_S,
        result_ttl=RESULT_TTL_S,
        failure_ttl=RESULT_TTL_S,
        meta={"project_id": str(project.id)},
    )
    db.refresh(project)
    return ProjectCreated(
        project=_project_out(project, []),
        job=JobRef(id=job.id, status=job.get_status().value, url=f"/api/jobs/{job.id}"),
    )


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: uuid.UUID, db: Session = Depends(get_db)) -> ProjectOut:
    project = db.get(m.Project, project_id)
    if project is None:
        raise NotFound("프로젝트")
    snaps = db.scalars(
        select(m.Snapshot).where(m.Snapshot.project_id == project_id).order_by(m.Snapshot.viewport)
    ).all()
    return _project_out(project, list(snaps))


@router.get("/snapshots/{snapshot_id}/{kind}", responses={200: {"content": {"image/png": {}}}})
def get_snapshot_file(snapshot_id: uuid.UUID, kind: str, db: Session = Depends(get_db)) -> Response:
    """원본 스크린샷·HTML·스타일 트리. 저장소 주소는 브라우저에서 닿지 않으므로 API가 대신 내려 준다."""
    if kind not in _FILE_KINDS:
        raise NotFound("파일 종류")
    snap = db.get(m.Snapshot, snapshot_id)
    if snap is None:
        raise NotFound("스냅샷")
    if snap.expires_at <= datetime.now(UTC):
        raise AppError(410, "EXPIRED", "원본은 24시간 뒤 삭제됩니다. 다시 수집해 주세요.")
    attr, ctype = _FILE_KINDS[kind]
    return Response(
        content=storage.get_object(getattr(snap, attr)),
        media_type=ctype,
        headers={"Cache-Control": "private, max-age=3600"},
    )
