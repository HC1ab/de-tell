"""참고 디자인 입력과 스타일 DNA 확인·수정 (PRD 10.2, 14.4절, FR-10). 담당: #29·#30

- POST /api/projects/{id}/reference: 참고 URL을 받아 DNA 추출 작업을 넣는다 (결과는 GET /api/jobs/{id}의 result.style_dna_id)
- GET /api/style-dnas/{id}: 추출 결과
- PATCH /api/style-dnas/{id}: 사용자가 고치고 확정. DNA 스키마에 없는 필드(배치·로고·이미지·문구)는 422
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, UploadFile, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from api.deps import get_db, get_queues
from api.schemas import JobRef, ReferenceCreate, StyleDnaOut, StyleDnaPatch
from common import storage
from common.db import models as m
from common.errors import AppError, NotFound
from common.queue import COLLECT_TIMEOUT_S, RESULT_TTL_S
from worker.collector.urls import CollectError, validate_url
from worker.contracts.dna import StyleDna
from worker.utils.config import load_yaml

router = APIRouter(tags=["reference"])


def _dna_out(row: m.StyleDnaRow) -> StyleDnaOut:
    return StyleDnaOut(
        id=row.id,
        project_id=row.project_id,
        source_type=row.source_type,
        source_url=row.source_url,
        dna=row.dna,
        confirmed_by_user=row.confirmed_by_user,
    )


@router.post("/projects/{project_id}/reference", status_code=status.HTTP_202_ACCEPTED, response_model=JobRef)
def create_reference(
    project_id: uuid.UUID, body: ReferenceCreate, db: Session = Depends(get_db), queues=Depends(get_queues)
) -> JobRef:
    """참고 디자인 URL에서 스타일 DNA를 뽑는 작업을 시작한다. 로그인이 필요한 페이지는 작업에서 거부된다."""
    if db.get(m.Project, project_id) is None:
        raise NotFound("프로젝트")
    try:
        url = validate_url(body.url)
    except CollectError as e:
        raise AppError(400, e.code, e.message, e.hint) from e
    job = queues("collect").enqueue(
        "worker.tasks.extract_reference_url",
        str(project_id),
        url,
        job_timeout=COLLECT_TIMEOUT_S,
        result_ttl=RESULT_TTL_S,
        failure_ttl=RESULT_TTL_S,
        meta={"project_id": str(project_id), "kind": "reference"},
    )
    return JobRef(id=job.id, status=job.get_status().value, url=f"/api/jobs/{job.id}")


_IMAGE_TYPES = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}


def _image_type(data: bytes) -> str | None:
    return next((ct for magic, ct in _IMAGE_TYPES.items() if data.startswith(magic)), None)


@router.post(
    "/projects/{project_id}/reference/screenshots",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobRef,
)
def create_reference_from_screenshots(
    project_id: uuid.UUID,
    files: list[UploadFile] = File(description="참고 디자인 스크린샷 1~3장 (PNG·JPG)"),
    db: Session = Depends(get_db),
    queues=Depends(get_queues),
) -> JobRef:
    """스크린샷에서 스타일 DNA를 뽑는 작업을 시작한다. 이미지는 원본과 같이 24시간 뒤 지워진다."""
    if db.get(m.Project, project_id) is None:
        raise NotFound("프로젝트")
    if not 1 <= len(files) <= 3:
        raise AppError(400, "TOO_MANY_FILES", "참고 스크린샷은 1~3장까지 올릴 수 있습니다.")
    limit = load_yaml("style.yaml")["screenshot"]["max_upload_mb"] * 1024 * 1024
    batch = uuid.uuid4().hex[:8]
    keys = []
    for i, f in enumerate(files):
        data = f.file.read(limit + 1)
        if len(data) > limit:
            raise AppError(413, "FILE_TOO_LARGE", f"한 장에 {limit // (1024 * 1024)}MB까지 올릴 수 있습니다.")
        ctype = _image_type(data)
        if ctype is None:
            raise AppError(400, "UNSUPPORTED_IMAGE", "PNG나 JPG 이미지만 올릴 수 있습니다.")
        ext = "png" if ctype == "image/png" else "jpg"
        keys.append(
            storage.put_object(
                storage.original_key(str(project_id), f"reference-{batch}", f"{i}.{ext}"), data, ctype
            )
        )
    job = queues("collect").enqueue(
        "worker.tasks.extract_reference_screenshots",
        str(project_id),
        keys,
        job_timeout=COLLECT_TIMEOUT_S,
        result_ttl=RESULT_TTL_S,
        failure_ttl=RESULT_TTL_S,
        meta={"project_id": str(project_id), "kind": "reference"},
    )
    return JobRef(id=job.id, status=job.get_status().value, url=f"/api/jobs/{job.id}")


@router.get("/style-dnas/{dna_id}", response_model=StyleDnaOut)
def get_style_dna(dna_id: uuid.UUID, db: Session = Depends(get_db)) -> StyleDnaOut:
    row = db.get(m.StyleDnaRow, dna_id)
    if row is None:
        raise NotFound("스타일 DNA")
    return _dna_out(row)


@router.patch("/style-dnas/{dna_id}", response_model=StyleDnaOut)
def update_style_dna(dna_id: uuid.UUID, body: StyleDnaPatch, db: Session = Depends(get_db)) -> StyleDnaOut:
    """추출 결과를 고치고(보낸 필드만 바뀜) confirmed=true로 확정한다. 글꼴 후보는 무료 글꼴 풀 안에서만."""
    row = db.get(m.StyleDnaRow, dna_id)
    if row is None:
        raise NotFound("스타일 DNA")
    changes = body.model_dump(exclude_unset=True, exclude={"confirmed"})
    if "font_candidates" in changes:
        pool = {f["family"].lower() for f in load_yaml("fonts.yaml").get("pool") or []}
        unknown = [f for f in changes["font_candidates"] if f.lower() not in pool]
        if unknown:
            raise AppError(
                422,
                "FONT_NOT_FREE",
                "무료 라이선스 글꼴 풀에 없는 글꼴은 고를 수 없습니다.",
                details={"fonts": unknown},
            )
    try:
        dna = StyleDna.model_validate({**row.dna.model_dump(mode="json"), **changes})
    except ValidationError as e:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "스타일 DNA 형식이 올바르지 않습니다.",
            details={"errors": e.errors(include_url=False, include_context=False)},
        ) from e
    if body.confirmed is not None:
        dna = dna.model_copy(update={"confirmed_by_user": body.confirmed})
        row.confirmed_by_user = body.confirmed
    row.dna = dna
    db.commit()
    db.refresh(row)
    return _dna_out(row)
