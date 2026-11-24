"""전후 비교 공유 링크 (FR-22, #52).

- 만들 때 '스크린샷 30일 보관' 동의를 받는다 (consent=true가 아니면 거절)
- 전후 스크린샷만 shared/{id}/로 복사한다. 원본 HTML·스타일 트리·사이트 주소는 공유 응답에 넣지 않는다
- 로그인 없이 열람한다. 그래서 ID는 추측할 수 없는 무작위 토큰이고, 검색엔진에 안 잡히게 noindex를 붙인다
- 30일 뒤 정리 작업(worker.cleanup)이 파일과 행을 지운다. 버킷 수명 규칙(shared/ 31일)은 안전망
"""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.deps import get_db
from common import storage
from common.db import models as m
from common.errors import AppError, NotFound

router = APIRouter(tags=["shares"])

VIEWPORTS = ("desktop", "mobile")
_NOINDEX = {"X-Robots-Tag": "noindex, nofollow"}


class ShareCreate(BaseModel):
    consent: bool = Field(
        description="'공유를 위해 전후 스크린샷을 30일 동안 보관하는 데 동의합니다' (FR-22)"
    )


class ShareImages(BaseModel):
    before: str
    after: str


class ShareOut(BaseModel):
    id: str
    label: str = Field(description="conservative·balanced·bold")
    created_at: datetime
    expires_at: datetime
    images: dict[str, ShareImages] = Field(description="뷰포트별 전후 스크린샷 주소 (desktop·mobile)")


def _out(s: m.Share) -> ShareOut:
    base = f"/api/shares/{s.id}"
    return ShareOut(
        id=s.id,
        label=s.label,
        created_at=s.created_at,
        expires_at=s.expires_at,
        images={
            vp: ShareImages(before=f"{base}/before-{vp}.png", after=f"{base}/after-{vp}.png")
            for vp in s.viewports
        },
    )


def _live_share(db: Session, share_id: str) -> m.Share:
    share = db.get(m.Share, share_id)
    if share is None:
        raise NotFound("공유 링크")
    if share.expires_at <= datetime.now(UTC):
        raise AppError(410, "EXPIRED", "공유 링크는 30일 뒤 만료됩니다.")
    return share


@router.post("/restyles/{restyle_id}/shares", status_code=status.HTTP_201_CREATED, response_model=ShareOut)
def create_share(restyle_id: uuid.UUID, body: ShareCreate, db: Session = Depends(get_db)) -> ShareOut:
    """전후 비교 공유 링크를 만든다. 결과 화면의 '공유' 버튼에서 동의를 받은 뒤 부른다."""
    if not body.consent:
        raise AppError(400, "CONSENT_REQUIRED", "공유하려면 스크린샷 30일 보관에 동의해 주세요.")
    r = db.get(m.Restyle, restyle_id)
    if r is None or not r.visible:
        raise NotFound("안")
    project = db.get(m.Project, r.project_id)
    if project.originals_purged_at is not None:
        raise AppError(410, "EXPIRED", "원본이 24시간 뒤 삭제되어 공유 링크를 만들 수 없습니다.")

    share_id = secrets.token_urlsafe(16)  # 128비트, 22자
    snaps = {
        s.viewport: s
        for s in db.scalars(select(m.Snapshot).where(m.Snapshot.project_id == r.project_id)).all()
    }
    copied: list[str] = []
    for vp in VIEWPORTS:
        if vp not in snaps:
            continue
        try:
            storage.copy_object(snaps[vp].screenshot_path, storage.shared_key(share_id, f"before-{vp}.png"))
            storage.copy_object(
                storage.result_key(str(r.project_id), str(r.id), f"{vp}.png"),
                storage.shared_key(share_id, f"after-{vp}.png"),
            )
            copied.append(vp)
        except Exception:  # 그 뷰포트 스크린샷이 없으면 빼고 진행
            storage.delete_prefix(storage.shared_key(share_id, f"before-{vp}"))
    if not copied:
        raise AppError(409, "NO_SCREENSHOTS", "공유할 전후 스크린샷이 없습니다.")

    share = m.Share(
        id=share_id, restyle_id=r.id, label=r.label, viewports=copied, consented_at=datetime.now(UTC)
    )
    db.add(share)
    db.commit()
    db.refresh(share)
    return _out(share)


@router.get("/shares/{share_id}", response_model=ShareOut)
def get_share(share_id: str, response: Response, db: Session = Depends(get_db)) -> ShareOut:
    """공유 페이지 데이터. 로그인 없이 열람."""
    response.headers.update(_NOINDEX)
    return _out(_live_share(db, share_id))


@router.get("/shares/{share_id}/{name}", responses={200: {"content": {"image/png": {}}}})
def get_share_image(share_id: str, name: str, db: Session = Depends(get_db)) -> Response:
    share = _live_share(db, share_id)
    allowed = {f"{side}-{vp}.png" for side in ("before", "after") for vp in share.viewports}
    if name not in allowed:
        raise NotFound("이미지")
    try:
        body = storage.get_object(storage.shared_key(share_id, name))
    except Exception as e:
        raise NotFound("이미지") from e
    return Response(
        body, media_type="image/png", headers={"Cache-Control": "private, max-age=3600", **_NOINDEX}
    )
