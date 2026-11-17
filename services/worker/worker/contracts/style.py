"""스타일 벡터 6축 (PRD 14.7절). 다양성·클리셰·양방향 가드가 공통으로 쓴다. 거리 계산은 #42."""

from __future__ import annotations

from enum import IntEnum, StrEnum

from pydantic import BaseModel, Field


class Temperature(StrEnum):
    WARM = "warm"
    NEUTRAL = "neutral"
    COOL = "cool"


class FontClass(StrEnum):
    SERIF = "serif"
    SANS = "sans"
    DISPLAY = "display"
    HANDWRITING = "handwriting"


class RadiusGrade(IntEnum):
    SHARP = 0  # 0~2px
    SOFT = 1  # 4~8px
    ROUND = 2  # 12px 이상


class ShadowGrade(IntEnum):
    NONE = 0
    LIGHT = 1  # blur < 12px
    STRONG = 2


class Density(StrEnum):
    TIGHT = "tight"
    NORMAL = "normal"
    LOOSE = "loose"


class StyleVector(BaseModel):
    accent_hue: float = Field(ge=0, lt=360, description="강조색 OKLCH h")
    temperature: Temperature
    font_class: FontClass
    radius: RadiusGrade
    shadow: ShadowGrade
    density: Density
