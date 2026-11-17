"""가드 결과 (PRD 7·8·10.2·11절, 14.3절 guard_checks 테이블)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class GuardKind(StrEnum):
    PRESERVATION = "preservation"  # 구조 보존 #28
    REGATE = "regate"  # 재진단 게이트 #37
    DIVERSITY = "diversity"  # 3안 다양성 #42
    CLICHE = "cliche"  # 새 클리셰 #43
    REFERENCE = "reference"  # 참고 디자인 양방향 #44


class GuardResult(BaseModel):
    kind: GuardKind
    passed: bool
    reasons: list[str] = Field(default_factory=list, description="실패 이유. 화면에 그대로 보여 줄 수 있게")
    retry_signals: list[str] = Field(
        default_factory=list, description="다시 적용할 신호 규칙 (재진단 게이트)"
    )
    retry_axes: list[str] = Field(default_factory=list, description="다시 뽑을 스타일 축 (다양성·클리셰)")
    details: dict = Field(default_factory=dict, description="섹션별 IoU 같은 측정값")
