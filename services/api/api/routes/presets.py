"""스타일 프리셋 목록과 추천 순위 (PRD 14.4절 GET /api/presets, FR-09). 담당: #17"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.deps import get_db
from api.schemas import PresetOut, PresetsOut
from common import storage
from common.db import models as m
from common.errors import AppError, NotFound
from worker.collector.schema import StyleTree
from worker.presets import load_presets, recommend_for_tree

router = APIRouter(tags=["presets"])


def _desktop_tree(db: Session, project_id: uuid.UUID) -> StyleTree:
    if db.get(m.Project, project_id) is None:
        raise NotFound("프로젝트")
    snap = db.scalars(
        select(m.Snapshot)
        .where(m.Snapshot.project_id == project_id, m.Snapshot.viewport == "desktop")
        .order_by(m.Snapshot.created_at.desc())
    ).first()
    if snap is None:
        raise AppError(409, "NOT_COLLECTED", "아직 수집이 끝나지 않았습니다.")
    if snap.expires_at <= datetime.now(UTC):
        raise AppError(410, "EXPIRED", "원본은 24시간 뒤 삭제됩니다. 다시 수집해 주세요.")
    return StyleTree.model_validate_json(storage.get_object(snap.styles_path))


@router.get("/presets", response_model=PresetsOut)
def list_presets(
    project_id: uuid.UUID | None = Query(None, description="주면 이 프로젝트 원본으로 추천 순위를 매긴다"),
    db: Session = Depends(get_db),
) -> PresetsOut:
    """프리셋 6종. project_id가 있으면 추천 순서(1순위가 맨 앞)와 이유를 함께 준다."""
    if project_id is None:
        return PresetsOut(presets=[PresetOut.from_range(p) for p in load_presets().values()])
    recs = recommend_for_tree(_desktop_tree(db, project_id))
    return PresetsOut(
        presets=[PresetOut.from_range(r.preset, rank=i + 1, reasons=r.reasons) for i, r in enumerate(recs)],
        recommended=recs[0].preset.id.value,
    )
