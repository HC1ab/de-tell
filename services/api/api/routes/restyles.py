"""3안 생성 시작·조회 (PRD 14.4절, FR-12·14·16). 생성은 restyle 큐의 worker.tasks.restyle_project가 한다."""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.deps import get_db, get_queues
from api.schemas import JobRef
from common import storage
from common.db import models as m
from common.errors import AppError, NotFound
from common.queue import RESULT_TTL_S
from worker.contracts.diagnosis import SignalDelta
from worker.contracts.selection import Selection
from worker.contracts.style import StyleVector
from worker.contracts.tokens import InlineEdit, Suggestion, Variant

router = APIRouter(tags=["restyles"])

RESTYLE_TIMEOUT_S = 240  # worker.tasks.RESTYLE_TIMEOUT_S와 같게 (API 이미지는 worker.tasks를 불러오지 않음)


class RestyleStarted(BaseModel):
    selection_id: uuid.UUID
    job: JobRef


class GuardOut(BaseModel):
    kind: str
    passed: bool
    attempts: int
    reasons: list[str] = Field(default_factory=list)


class ChangeOut(BaseModel):
    cause_type: str = Field(description="signal·user_choice")
    cause_id: str = Field(description="S01 같은 신호 ID 또는 mood·preset 같은 선택 ID")
    selector: str
    property: str
    before: str
    after: str


class ReferenceOut(BaseModel):
    """참고 디자인 반영 표시값 (FR-18·26). 참고 디자인을 쓰지 않았으면 응답에서 null."""

    strength: int | None = Field(description="이 안에 최종 적용한 반영 강도 (참고 가드가 낮췄으면 낮춘 값)")
    stack: int = Field(description="반영한 속성 수")
    retention: float = Field(description="원본 유지율 0~1")
    reflection: float = Field(description="참고 반영률 0~1")
    different_axes: int | None = Field(description="참고 디자인과 다른 스타일 축 수 (6축 중)")


class RestyleFiles(BaseModel):
    patch: str
    desktop: str
    mobile: str


class RestyleOut(BaseModel):
    id: uuid.UUID
    selection_id: uuid.UUID
    variant: int
    label: str = Field(description="conservative·balanced·bold (보수적·균형·과감)")
    visible: bool = Field(
        description="보존 검증(과 참고 디자인을 썼다면 참고 가드)을 통과했는가. False면 화면에 보여 주지 않는다"
    )
    score_after: float | None = Field(
        description="수정 후 신호 점수 0~100 (재진단 게이트가 같은 검사기로 다시 판정). 수정 전 점수는 GET .../diagnosis"
    )
    signals: list[SignalDelta] = Field(
        default_factory=list,
        description="신호별 수정 전후 강도·점수 (#114). 전후 모두 0인 신호는 빠진다. 이름·등급은 진단과 같다",
    )
    remaining_signals: list[str] = Field(
        default_factory=list,
        description="3회 보정 뒤에도 남은 '없앨 수 있는' P0 신호 ID (재진단 게이트). 이유는 guards[kind=regate].reasons",
    )
    reference: ReferenceOut | None = Field(None, description="참고 디자인 반영 지표 (FR-18·26)")
    token_plan: Variant
    style_vector: StyleVector | None
    guards: list[GuardOut]
    changes: list[ChangeOut]
    suggestions: list[Suggestion] = Field(
        default_factory=list,
        description="고치지 않고 제안만 하는 것 (#38: S17 상투 문구·출처 없는 수치, S08 라벨 삭제, S14·S15·배치). "
        "결과 파일과 함께 24시간 뒤 지워지면 빈 목록",
    )
    files: RestyleFiles
    prompt_version: str
    model_version: str


class RestyleList(BaseModel):
    selection_id: uuid.UUID
    restyles: list[RestyleOut]


def _reference(r: m.Restyle) -> ReferenceOut | None:
    """참고 가드 결과에 함께 저장한 지표 (worker.pipeline.ReferenceMetrics)."""
    g = next((g for g in r.guard_checks if g.kind == "reference"), None)
    metrics = g.result.details.get("metrics") if g else None
    return ReferenceOut.model_validate(metrics) if metrics else None


def _suggestions(r: m.Restyle) -> list[Suggestion]:
    """워커가 저장한 suggestions.json. 제안이 없던 안이나 지워진 결과는 파일이 없다."""
    try:
        raw = storage.get_object(storage.result_key(str(r.project_id), str(r.id), "suggestions.json"))
    except Exception:
        return []
    return [Suggestion.model_validate(x) for x in json.loads(raw)]


def _out(r: m.Restyle) -> RestyleOut:
    base = f"/api/restyles/{r.id}/files"
    return RestyleOut(
        id=r.id,
        selection_id=r.selection_id,
        variant=r.variant,
        label=r.label,
        visible=r.visible,
        score_after=r.score_after,
        signals=r.signal_scores or [],
        remaining_signals=next(
            (g.result.retry_signals for g in r.guard_checks if g.kind == "regate" and not g.passed), []
        ),
        reference=_reference(r),
        token_plan=r.token_plan,
        style_vector=r.style_vector,
        guards=[
            GuardOut(kind=g.kind, passed=g.passed, attempts=g.attempts, reasons=g.result.reasons)
            for g in r.guard_checks
        ],
        changes=[ChangeOut.model_validate(c, from_attributes=True) for c in r.changes],
        suggestions=_suggestions(r),
        files=RestyleFiles(
            patch=f"{base}/patch.css", desktop=f"{base}/desktop.png", mobile=f"{base}/mobile.png"
        ),
        prompt_version=r.prompt_version,
        model_version=r.model_version,
    )


@router.post(
    "/projects/{project_id}/restyles", status_code=status.HTTP_202_ACCEPTED, response_model=RestyleStarted
)
def start_restyle(
    project_id: uuid.UUID, body: Selection, db: Session = Depends(get_db), queues=Depends(get_queues)
) -> RestyleStarted:
    """잠금·색감·프리셋·참고 디자인 선택으로 3안 생성을 시작한다. 결과는 job 완료 뒤 GET /api/selections/{id}/restyles."""
    project = db.get(m.Project, project_id)
    if project is None:
        raise NotFound("프로젝트")
    if project.originals_purged_at is not None:
        raise AppError(410, "EXPIRED", "원본은 24시간 뒤 삭제됩니다. 다시 수집해 주세요.")
    if db.scalar(select(m.Snapshot.id).where(m.Snapshot.project_id == project_id).limit(1)) is None:
        raise AppError(
            409, "NOT_COLLECTED", "아직 수집이 끝나지 않았습니다. 수집 작업이 끝난 뒤 다시 시도해 주세요."
        )
    dna_id: uuid.UUID | None = None
    if body.reference_dna_id:
        try:
            dna_id = uuid.UUID(body.reference_dna_id)
        except ValueError as e:
            raise NotFound("참고 디자인") from e
        dna = db.get(m.StyleDnaRow, dna_id)
        # 다른 프로젝트의 참고 디자인은 쓸 수 없다 (남이 올린 참고 디자인을 ID만으로 가져다 쓰지 못하게)
        if dna is None or dna.project_id != project_id:
            raise NotFound("참고 디자인")

    sel = m.Selection(
        project_id=project_id,
        locks=body.locks,
        mood=body.mood.value if body.mood else None,
        main_color=body.main_color,
        preset=body.preset.value if body.preset else None,
        reference_dna_id=dna_id,
        reference_attrs=body.reference_attrs,
        reference_strength=body.reference_strength,
        strength=body.strength.value,
    )
    db.add(sel)
    db.commit()
    job = queues("restyle").enqueue(
        "worker.tasks.restyle_project",
        str(sel.id),
        job_timeout=RESTYLE_TIMEOUT_S,
        result_ttl=RESULT_TTL_S,
        failure_ttl=RESULT_TTL_S,
        meta={"project_id": str(project_id), "selection_id": str(sel.id)},
    )
    return RestyleStarted(
        selection_id=sel.id, job=JobRef(id=job.id, status=job.get_status().value, url=f"/api/jobs/{job.id}")
    )


@router.get("/selections/{selection_id}/restyles", response_model=RestyleList)
def list_restyles(
    selection_id: uuid.UUID,
    include_hidden: bool = Query(
        False, description="숨긴 안(보존 검증 또는 참고 디자인 가드에 실패한 안)도 포함 (디버깅용)"
    ),
    db: Session = Depends(get_db),
) -> RestyleList:
    if db.get(m.Selection, selection_id) is None:
        raise NotFound("선택")
    q = select(m.Restyle).where(m.Restyle.selection_id == selection_id).order_by(m.Restyle.variant)
    if not include_hidden:
        q = q.where(m.Restyle.visible.is_(True))
    return RestyleList(selection_id=selection_id, restyles=[_out(r) for r in db.scalars(q).all()])


@router.get("/restyles/{restyle_id}", response_model=RestyleOut)
def get_restyle(restyle_id: uuid.UUID, db: Session = Depends(get_db)) -> RestyleOut:
    r = db.get(m.Restyle, restyle_id)
    if r is None:
        raise NotFound("안")
    return _out(r)


def _ensure_not_purged(db: Session, r: m.Restyle) -> None:
    """결과 파일은 원본과 함께 24시간 뒤 지워진다 (#21)."""
    if db.get(m.Project, r.project_id).originals_purged_at is not None:
        raise AppError(410, "EXPIRED", "결과 파일은 원본과 함께 24시간 뒤 삭제됩니다. 다시 수집해 주세요.")


_FILES = {"patch.css": "text/css; charset=utf-8", "desktop.png": "image/png", "mobile.png": "image/png"}


@router.get(
    "/restyles/{restyle_id}/files/{name}", responses={200: {"content": {"image/png": {}, "text/css": {}}}}
)
def get_restyle_file(restyle_id: uuid.UUID, name: str, db: Session = Depends(get_db)) -> Response:
    """CSS 패치와 패치를 적용한 미리보기 스크린샷 (전후 비교 화면용)."""
    if name not in _FILES:
        raise NotFound("파일 종류")
    r = db.get(m.Restyle, restyle_id)
    if r is None:
        raise NotFound("안")
    _ensure_not_purged(db, r)
    try:
        body = storage.get_object(storage.result_key(str(r.project_id), str(r.id), name))
    except Exception as e:  # 저장소에 없음
        raise NotFound("파일") from e
    return Response(content=body, media_type=_FILES[name], headers={"Cache-Control": "private, max-age=3600"})


@router.get(
    "/restyles/{restyle_id}/export",
    responses={200: {"content": {"application/zip": {}}, "description": "패치·토큰·수정 HTML 묶음"}},
)
def export_restyle(restyle_id: uuid.UUID, db: Session = Depends(get_db)) -> Response:
    """내보내기 (FR-20): 패치 CSS + 토큰 JSON + 수정 HTML. 결과 파일은 원본과 함께 24시간 뒤 지워진다 (410)."""
    from worker.export import ExportInput, build_export

    r = db.get(m.Restyle, restyle_id)
    if r is None:
        raise NotFound("안")
    _ensure_not_purged(db, r)
    pid, rid = str(r.project_id), str(r.id)
    filename = f"detell-{r.variant}-{r.label}.zip"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}

    done = db.scalar(select(m.Export).where(m.Export.restyle_id == r.id).limit(1))
    if done is not None:
        try:
            return Response(storage.get_object(done.html_path), media_type="application/zip", headers=headers)
        except Exception:
            pass  # 저장소에서 지워졌으면 다시 만든다

    project = db.get(m.Project, r.project_id)
    try:
        css = storage.get_object(storage.result_key(pid, rid, "patch.css")).decode("utf-8")
    except Exception as e:  # 저장 중 실패했거나 지워진 결과
        raise NotFound("패치 파일") from e
    try:
        tokens = json.loads(storage.get_object(storage.result_key(pid, rid, "tokens.json")))
    except Exception:
        tokens = {}
    try:  # 인라인 값이 없던 안은 파일이 없다
        raw = json.loads(storage.get_object(storage.result_key(pid, rid, "inline.json")))
        inline = [InlineEdit.model_validate(e) for e in raw]
    except Exception:
        inline = []
    inp = ExportInput(kind=project.source_type, label=r.label, css=css, tokens=tokens, inline=inline)
    if project.originals_purged_at is None:
        if project.source_type == "zip":
            inp.upload_zip = storage.get_object(storage.upload_key(pid))
        else:
            snap = db.scalar(
                select(m.Snapshot).where(
                    m.Snapshot.project_id == r.project_id, m.Snapshot.viewport == "desktop"
                )
            )
            if snap is not None:
                inp.dom = storage.get_object(snap.dom_path).decode("utf-8")
                inp.final_url = snap.final_url

    data = build_export(inp)
    key = storage.put_object(storage.result_key(pid, rid, "export.zip"), data, "application/zip")
    db.add(
        m.Export(
            restyle_id=r.id,
            html_path=key,  # 수정 HTML이 든 내보내기 묶음(zip)
            patch_path=storage.result_key(pid, rid, "patch.css"),
            tokens_path=storage.result_key(pid, rid, "tokens.json"),
        )
    )
    db.commit()
    return Response(data, media_type="application/zip", headers=headers)
