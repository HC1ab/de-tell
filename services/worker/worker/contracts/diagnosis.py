"""진단 결과 (PRD 6.1절, 14.3절 diagnoses 테이블)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class Grade(StrEnum):
    P0 = "P0"  # 일반인도 알아봄
    P1 = "P1"  # 디자이너·개발자가 알아봄
    P2 = "P2"  # 완성도 문제


class FixGroup(StrEnum):
    """수정으로 줄일 수 있는 정도 (6.1절 '수정 묶음')."""

    REMOVABLE = "removable"  # 없앨 수 있음
    MITIGATE = "mitigate"  # 완화만 가능 (배치 유지)
    SUGGEST = "suggest"  # 제안만 (내용 불변)


class PatternLevel(StrEnum):
    LOW = "low"  # 0~1개
    MEDIUM = "medium"  # 2~3개
    HIGH = "high"  # 4개 이상


class SignalResult(BaseModel):
    """검사기 하나의 출력. 모든 검사기가 이 모양으로 돌려준다 (14.5절)."""

    strength: float = Field(ge=0, le=1, description="해당 요소 비율 0~1. 0이면 신호 없음")
    selectors: list[str] = Field(default_factory=list, description="근거 요소 선택자 (화면 하이라이트용)")
    note: str = Field("", description="사람이 읽는 한 줄 근거. 예: '버튼 4개 중 3개가 보라색'")


class SignalScore(BaseModel):
    id: str  # "S01"
    name: str
    area: str
    grade: Grade
    weight: float
    group: FixGroup
    strength: float
    score: float = Field(description="weight × strength")
    selectors: list[str] = Field(default_factory=list)
    note: str = ""
    source: str = Field("", description="근거 출처 (6.1절 표의 '근거')")
    implemented: bool = Field(True, description="검사기가 아직 없으면 False (점수 0으로 계산)")


class Diagnosis(BaseModel):
    total_score: float = Field(description="0~100, Σ(배점 × 강도)")
    removable_score: float = Field(description="'없앨 수 있음' 묶음 점수 합")
    pattern_count: int = Field(description="강도가 pattern_levels.min_strength(기본 0.1)를 넘는 신호 수")
    pattern_level: PatternLevel
    signals: list[SignalScore]


class Verdict(BaseModel):
    """'AI 같다' 판정 (가장 가까운 기준점 방식, #110). 신호 점수(0~100)와 따로 보여 준다.

    사이트의 신호·후보 강도를 빌더 기준점(Gamma·Replit·Lovable)과 디자이너 기준점 중 가장 가까운 쪽으로 보낸다.
    가장 가까운 게 빌더면 AI 같다. 기준점 값은 config/builder_profiles.yaml (eval/builder_thresholds.py --write).
    """

    looks_ai: bool
    nearest: str = Field(description="가장 가까운 기준점: gamma·replit·lovable·designer")
    distances: dict[str, float] = Field(description="기준점별 거리 (작을수록 비슷)")
    evidence: list[str] = Field(
        default_factory=list,
        description="가장 가까운 빌더의 'AI 티' 신호 중 이 사이트에 있는 것 (설명용, 신호·후보 ID)",
    )
    evidence_names: list[str] = Field(
        default_factory=list,
        description="evidence와 같은 순서의 한글 신호 이름 (예전에 저장된 판정에는 없어 빈 목록)",
    )
    detected_builder: str | None = Field(None, description="주소·배지로 확인한 빌더. 모르면 None")
    builder_score: float | None = Field(None, description="확인한 빌더 전용 프로필 점수 0~100")
    builder_threshold: float | None = Field(
        None, description="그 빌더 전용 기준점. 점수가 이 이상이면 그 빌더 기준으로도 AI 같다"
    )
    candidates: dict[str, float] = Field(
        default_factory=dict, description="후보 신호 강도 (C01~C08, 점수 미포함)"
    )


class SignalDelta(BaseModel):
    """한 안의 신호별 수정 전후 (#114). 3안 비교 화면이 그대로 그린다."""

    id: str  # "S01"
    name: str
    grade: Grade
    group: FixGroup
    weight: float
    strength_before: float
    strength_after: float
    score_before: float
    score_after: float


def signal_deltas(before: Diagnosis, after: Diagnosis | None) -> list[SignalDelta]:
    """수정 전 진단과 같은 안의 수정 후 진단을 신호별로 맞춘다. 전후 모두 0인 신호는 뺀다."""
    after_by_id = {s.id: s for s in after.signals} if after else {}
    out = []
    for b in before.signals:
        a = after_by_id.get(b.id)
        sa, pa = (a.strength, a.score) if a else (0.0, 0.0)
        if b.strength == 0 and sa == 0:
            continue
        out.append(
            SignalDelta(
                id=b.id,
                name=b.name,
                grade=b.grade,
                group=b.group,
                weight=b.weight,
                strength_before=b.strength,
                strength_after=sa,
                score_before=b.score,
                score_after=pa,
            )  # fmt: skip
        )
    return out
