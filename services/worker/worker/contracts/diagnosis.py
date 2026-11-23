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
