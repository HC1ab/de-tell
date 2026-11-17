"""색 계산 공통 유틸 (coloraide 기반).

스타일 트리의 색 값(`rgb(...)`, `rgba(...)`, `oklch(...)`, `#hex`, `transparent`)을 그대로 넣으면 된다.
S01·S03·S04·S11 판정, 팔레트 엔진(#15), 참고 DNA(#29·#30), 다양성 가드(#42)가 같이 쓴다.
"""

from __future__ import annotations

import math
from typing import NamedTuple

from coloraide import Color

ACHROMATIC_C = 0.02  # 이보다 채도가 낮으면 색상각은 의미 없음 (회색)


class Oklch(NamedTuple):
    l: float  # noqa: E741  밝기 0~1
    c: float  # 채도 0~약 0.4
    h: float | None  # 색상각 0~360, 무채색이면 None
    alpha: float


def parse(css: str) -> Color | None:
    """CSS 색 문자열 → Color. 해석할 수 없으면 None."""
    try:
        return Color(css.strip())
    except (ValueError, TypeError):
        return None


def to_oklch(css: str) -> Oklch | None:
    c = parse(css)
    if c is None:
        return None
    lch = c.convert("oklch")
    light, chroma, hue = lch["lightness"], lch["chroma"], lch["hue"]
    no_hue = math.isnan(hue) or chroma < ACHROMATIC_C
    return Oklch(l=light, c=chroma, h=None if no_hue else hue % 360, alpha=c.alpha())


def is_visible(css: str) -> bool:
    """완전 투명이 아니면 True."""
    c = parse(css)
    return c is not None and c.alpha() > 0


def is_chromatic(css: str, min_chroma: float = 0.05) -> bool:
    o = to_oklch(css)
    return o is not None and o.alpha > 0 and o.c >= min_chroma


def hue_in(css: str, lo: float, hi: float, min_chroma: float = 0.0) -> bool:
    """색상각이 [lo, hi] 안인가. lo > hi면 360을 넘어 감싼 범위 (예: 330~20)."""
    o = to_oklch(css)
    if o is None or o.h is None or o.c < min_chroma:
        return False
    return lo <= o.h <= hi if lo <= hi else (o.h >= lo or o.h <= hi)


def flatten(fg: str, bg: str = "white") -> Color:
    """반투명 색을 배경 위에 합성한 불투명 색."""
    f, b = parse(fg), parse(bg)
    if f is None or b is None:
        raise ValueError(f"색을 해석할 수 없음: {fg!r}, {bg!r}")
    if b.alpha() < 1:
        b = Color.layer([b, Color("white")], space="srgb")
    return Color.layer([f, b], space="srgb")


def contrast(fg: str, bg: str) -> float:
    """WCAG 2.1 대비 (1~21). 반투명 글자색은 배경에 합성해서 잰다."""
    b = flatten(bg)
    f = Color.layer([parse(fg), b], space="srgb")
    return f.contrast(b, method="wcag21")


def delta_e(a: str, b: str) -> float:
    """CIEDE2000 색차. 3안 강조색 차이 기준은 20 이상 (11절)."""
    return parse(a).delta_e(parse(b), method="2000")


def to_hex(css: str) -> str | None:
    """불투명 #rrggbb (알파는 버림)."""
    c = parse(css)
    if c is None:
        return None
    return c.convert("srgb").fit("srgb").set("alpha", 1).to_string(hex=True)
