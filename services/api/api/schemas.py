"""API 요청·응답 모델. 프론트(#18~)는 /openapi.json으로 이 모양을 받아 간다."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from worker.contracts.diagnosis import PatternLevel, SignalScore, Verdict
from worker.contracts.dna import PaletteColor, StyleDna
from worker.contracts.style import Density, FontClass, RadiusGrade, ShadowGrade


class ErrorOut(BaseModel):
    code: str
    message: str
    hint: str | None = None


class ProjectCreate(BaseModel):
    url: str = Field(description="수집할 공개 URL (http·https)", examples=["https://example.com"])


class SnapshotFiles(BaseModel):
    screenshot: str
    dom: str
    styles: str


class SnapshotOut(BaseModel):
    id: uuid.UUID
    viewport: str
    final_url: str | None
    http_status: int | None
    created_at: datetime
    expires_at: datetime
    files: SnapshotFiles = Field(description="원본 파일 주소 (24시간 뒤 410)")


class ProjectOut(BaseModel):
    id: uuid.UUID
    source_type: str
    source_url: str | None
    created_at: datetime
    snapshots: list[SnapshotOut] = Field(default_factory=list)
    originals_expired: bool = Field(
        False, description="24시간이 지나 원본이 지워졌으면 True. 다시 수집해야 한다"
    )


class JobRef(BaseModel):
    id: str
    status: str
    url: str = Field(description="상태 조회 주소")


class ProjectCreated(BaseModel):
    project: ProjectOut
    job: JobRef
    entry: str | None = Field(None, description="zip 업로드일 때 진입 HTML 경로")


class DiagnoseRequest(BaseModel):
    locked: list[str] = Field(
        default_factory=list, description="잠근 요소 선택자. 이 요소와 하위는 판정에서 뺀다"
    )


class SignalOut(SignalScore):
    fix: str = Field(description="고칠 방법 한 줄 (FR-05)")
    target_count: int = Field(description="대상 요소 수 = 근거 선택자 수")


class DiagnosisOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    snapshot_id: uuid.UUID
    created_at: datetime
    total_score: float = Field(description="0~100")
    removable_score: float = Field(description="스타일 수정으로 없앨 수 있는 점수")
    pattern_count: int
    pattern_level: PatternLevel
    signals: list[SignalOut]
    verdict: Verdict | None = Field(
        None,
        description="'AI 같다' 판정 (가장 가까운 기준점, #110). 신호 점수와 따로 보여 준다. 판정 전 진단이면 null",
    )


class Progress(BaseModel):
    step: str
    percent: int


class JobOut(BaseModel):
    id: str
    queue: str
    status: str = Field(description="queued·started·finished·failed·deferred·scheduled·canceled·stopped")
    progress: Progress | None = None
    result: dict | None = Field(None, description="finished일 때 작업 결과")
    error: ErrorOut | None = Field(None, description="failed일 때 사용자에게 보여 줄 오류")
    enqueued_at: datetime | None = None
    ended_at: datetime | None = None


class PresetOut(BaseModel):
    """프리셋 하나. 범위 값의 뜻은 config/presets.yaml 머리말."""

    id: str
    name: str
    description: str
    ranges: dict = Field(
        description="스타일 벡터 축별 허용 범위 (accent_hue·temperature·font_class·radius·shadow·density)"
    )
    rank: int | None = Field(None, description="추천 순위 (project_id를 줬을 때)")
    reasons: list[str] = Field(default_factory=list, description="추천 이유")

    @classmethod
    def from_range(cls, p, rank: int | None = None, reasons: list[str] | None = None) -> PresetOut:
        ranges = p.model_dump(
            mode="json", include={"accent_hue", "temperature", "font_class", "radius", "shadow", "density"}
        )
        return cls(
            id=p.id.value,
            name=p.name,
            description=p.description,
            ranges=ranges,
            rank=rank,
            reasons=reasons or [],
        )


class PresetsOut(BaseModel):
    presets: list[PresetOut]
    recommended: str | None = Field(None, description="프리셋을 고르지 않았을 때 쓸 1순위 (FR-09)")


class ReferenceCreate(BaseModel):
    url: str = Field(
        description="참고 디자인 공개 URL (로그인이 필요한 페이지는 거부)", examples=["https://example.com"]
    )


class StyleDnaOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    source_type: str = Field(description="url · screenshot")
    source_url: str | None
    dna: StyleDna
    confirmed_by_user: bool


class StyleDnaPatch(BaseModel):
    """보낸 필드만 바뀐다. 배치·로고·이미지·문구 같은 필드는 받지 않는다 (FR-10)."""

    model_config = ConfigDict(extra="forbid")

    palette: list[PaletteColor] | None = None
    font_class: FontClass | None = None
    font_candidates: list[str] | None = Field(None, description="config/fonts.yaml 무료 글꼴 풀 안에서만")
    radius: RadiusGrade | None = None
    shadow: ShadowGrade | None = None
    density: Density | None = None
    confirmed: bool | None = Field(None, description="true면 사용자가 확인·확정한 것으로 기록")
