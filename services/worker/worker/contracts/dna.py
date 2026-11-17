"""참고 디자인 스타일 DNA (PRD 10.2절, 14.3절 style_dnas 테이블).

배치·섹션 구성·로고·이미지·문구·아이콘 원본은 **필드 자체를 두지 않는다** (FR-10).
extra="forbid"라 그런 필드를 넣으면 검증에서 실패한다.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from worker.contracts.style import Density, FontClass, RadiusGrade, ShadowGrade


class DnaSource(StrEnum):
    URL = "url"
    SCREENSHOT = "screenshot"


class PaletteColor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hex: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    role: str = Field(description="primary·accent·background·surface·text 등 추정 역할")
    area: float = Field(ge=0, le=1, description="면적 비율")


class StyleDna(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: DnaSource
    palette: list[PaletteColor]
    font_class: FontClass | None = None
    font_candidates: list[str] = Field(default_factory=list, description="비슷한 무료 글꼴 후보")
    radius: RadiusGrade | None = None
    shadow: ShadowGrade | None = None
    density: Density | None = Field(None, description="MVP는 표시만, 반영은 v1")
    confirmed_by_user: bool = False
