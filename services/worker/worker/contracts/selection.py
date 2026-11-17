"""사용자 선택 (PRD 10절, 14.3절 selections 테이블)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class Mood(StrEnum):
    WARM = "warm"  # 따뜻한
    CALM = "calm"  # 차분한
    VIVID = "vivid"  # 선명한
    MONO = "mono"  # 모노톤
    PASTEL = "pastel"  # 파스텔
    NATURAL = "natural"  # 자연색


class Preset(StrEnum):
    EDITORIAL = "editorial"  # 에디토리얼
    LOCAL_SHOP = "local_shop"  # 따뜻한 동네 가게
    TECH_MINIMAL = "tech_minimal"  # 테크 미니멀
    RETRO_POSTER = "retro_poster"  # 레트로 포스터
    BRUTALISM = "brutalism"  # 브루탈리즘
    HANDMADE = "handmade"  # 손맛 핸드메이드


class RefAttr(StrEnum):
    COLOR = "color"
    FONT = "font"
    SHAPE = "shape"


class Strength(StrEnum):
    """수정 강도 (7절). MVP는 MEDIUM 고정."""

    LIGHT = "light"
    MEDIUM = "medium"
    STRONG = "strong"


class Locks(BaseModel):
    colors: list[str] = Field(default_factory=list, description="잠근 색 (#rrggbb). 3안 모두 값 고정")
    selectors: list[str] = Field(
        default_factory=list, description="잠근 요소·섹션 선택자. 패치·신호에서 제외"
    )


class Selection(BaseModel):
    locks: Locks = Field(default_factory=Locks)
    mood: Mood | None = None
    main_color: str | None = Field(None, description="메인 색 직접 입력 (#rrggbb)")
    preset: Preset | None = Field(None, description="None이면 추천 1순위 프리셋 사용 (FR-09)")
    reference_dna_id: str | None = None
    reference_attrs: list[RefAttr] = Field(default_factory=list)
    reference_strength: int | None = Field(None, description="30·60·90")
    strength: Strength = Strength.MEDIUM

    @model_validator(mode="after")
    def _check_reference(self) -> Selection:
        # 10.2절 규칙: 강도 30·60·90, 글꼴은 60% 이상, 세 속성 모두면 상한 60%
        if self.reference_attrs:
            s = self.reference_strength
            if s not in (30, 60, 90):
                raise ValueError("reference_strength는 30·60·90 중 하나")
            if RefAttr.FONT in self.reference_attrs and s < 60:
                raise ValueError("글꼴 반영은 60% 이상에서만")
            if len(set(self.reference_attrs)) == 3 and s > 60:
                raise ValueError("세 속성을 모두 고르면 강도 상한은 60%")
        return self

    @property
    def color_fixed(self) -> bool:
        """11절 '색 고정 시 규칙' 적용 대상인가 (색 잠금, 메인 색 입력, 참고 색 반영)."""
        return bool(self.locks.colors or self.main_color or RefAttr.COLOR in self.reference_attrs)
