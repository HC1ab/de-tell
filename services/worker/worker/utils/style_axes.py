"""스타일 벡터 축 하나하나를 값에서 등급으로 바꾸는 공통 계산 (PRD 14.7절).

다양성 가드(#42)는 TokenSet에서, 참고 DNA(#29·#30)는 스타일 트리·스크린샷에서, 프리셋 추천(#17)은 원본 팔레트에서
같은 기준으로 축을 잰다. 기준값은 config/style.yaml, 글꼴 분류표는 config/fonts.yaml.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable

from worker.contracts.style import Density, FontClass, RadiusGrade, ShadowGrade, Temperature
from worker.utils.color import parse
from worker.utils.config import load_yaml
from worker.utils.css import font_families, px, shadows


def _cfg() -> dict:
    return load_yaml("style.yaml")


# ───────────── 색 ─────────────


def oklch_raw(css: str) -> tuple[float, float, float | None, float] | None:
    """(L, C, h, alpha). utils.color.to_oklch와 달리 채도가 아주 낮아도 색상각을 돌려준다 (크림·슬레이트 온도용)."""
    c = parse(css)
    if c is None:
        return None
    lch = c.convert("oklch")
    hue = lch["hue"]
    return lch["lightness"], lch["chroma"], None if math.isnan(hue) else hue % 360, c.alpha()


def _in_ranges(h: float, ranges: list[list[float]]) -> bool:
    return any(lo <= h <= hi for lo, hi in ranges)


def hue_direction(h: float) -> int:
    """따뜻함 +1, 차가움 -1, 그 밖 0."""
    t = _cfg()["temperature"]
    if _in_ranges(h, t["warm_hues"]):
        return 1
    if _in_ranges(h, t["cool_hues"]):
        return -1
    return 0


def palette_temperature(colors: Iterable[tuple[str, float]]) -> Temperature:
    """(색, 가중치) 목록 → 팔레트 온도. 가중치는 면적 비율이나 역할 가중치."""
    t = _cfg()["temperature"]
    weight = mass = lean = 0.0
    for css, w in colors:
        o = oklch_raw(css)
        if o is None or o[3] <= 0 or w <= 0:
            continue
        light, chroma, hue, _ = o
        weight += w
        if hue is None or chroma < t["min_chroma"]:
            continue
        mass += w * chroma
        lean += w * chroma * hue_direction(hue)
    if not weight or not mass or mass / weight < t["neutral_mass_max"]:
        return Temperature.NEUTRAL
    score = lean / mass
    if score >= t["lean_min"]:
        return Temperature.WARM
    if score <= -t["lean_min"]:
        return Temperature.COOL
    return Temperature.NEUTRAL


def hue_distance(a: float, b: float) -> float:
    """두 색상각의 차 (0~180)."""
    d = abs(a - b) % 360
    return 360 - d if d > 180 else d


# ───────────── 글꼴 ─────────────

_GENERIC = {
    "serif": FontClass.SERIF,
    "sans-serif": FontClass.SANS,
    "monospace": FontClass.SANS,
    "system-ui": FontClass.SANS,
    "cursive": FontClass.HANDWRITING,
    "fantasy": FontClass.DISPLAY,
}
_NAME_RULES: tuple[tuple[re.Pattern[str], FontClass], ...] = (
    (re.compile(r"script|hand|pen|brush|marker|손글씨|붓", re.I), FontClass.HANDWRITING),
    (re.compile(r"sans|gothic|dodum|grotesk|고딕|돋움", re.I), FontClass.SANS),
    (re.compile(r"serif|myeongjo|batang|garamond|명조|바탕", re.I), FontClass.SERIF),
    (re.compile(r"display|poster|black|heavy", re.I), FontClass.DISPLAY),
)


def font_table() -> dict[str, FontClass]:
    """글꼴 이름(소문자) → 분류. fonts.yaml의 pool과 known을 합친 것."""
    cfg = load_yaml("fonts.yaml")
    table = {name.lower(): FontClass(cls) for name, cls in (cfg.get("known") or {}).items()}
    for f in cfg.get("pool") or []:
        table[f["family"].lower()] = FontClass(f["class"])
    return table


def classify_family(name: str) -> FontClass | None:
    """글꼴 이름 하나를 분류. 모르면 None."""
    key = name.strip().strip("\"'").lower()
    if not key:
        return None
    table = font_table()
    if key in table:
        return table[key]
    if key in _GENERIC:
        return _GENERIC[key]
    for pattern, cls in _NAME_RULES:
        if pattern.search(key):
            return cls
    return None


def font_class(font_family: str) -> FontClass:
    """font-family 값 → 분류. 첫 글꼴로 정하고, 모르면 뒤의 글꼴·일반 계열을 본다. 끝까지 모르면 산세리프."""
    for fam in font_families(font_family):
        cls = classify_family(fam)
        if cls is not None:
            return cls
    return FontClass.SANS


def free_font_candidates(
    cls: FontClass, *, exclude: Iterable[str] = (), near_width: float | None = None, limit: int = 3
) -> list[str]:
    """같은 분류의 무료 글꼴 후보 (fonts.yaml pool). near_width를 주면 한글 폭이 가까운 것부터 (보존 검증 대비)."""
    skip = {e.lower() for e in exclude}
    pool = [
        f
        for f in load_yaml("fonts.yaml").get("pool") or []
        if f["class"] == cls.value and f["family"].lower() not in skip
    ]
    if near_width is not None:
        pool.sort(key=lambda f: abs((f.get("width") or near_width) - near_width))
    return [f["family"] for f in pool][:limit]


_WEIGHT_SUFFIX = re.compile(
    r"(?:thin|extralight|ultralight|light|regular|normal|book|medium|semibold|demibold|extrabold|ultrabold"
    r"|bold|black|heavy|italic|variable|placeholder)$"
)


def font_key(name: str) -> str:
    """글꼴 이름 비교용 키. 'IBM Plex Sans KR Regular'·'Pretendardvariable' → 'ibmplexsanskr'·'pretendard'."""
    key = re.sub(r"[^0-9a-z가-힣]", "", name.lower())
    while (m := _WEIGHT_SUFFIX.search(key)) and m.start() > 0:
        key = key[: m.start()]
    return key


def pool_family(font_family: str) -> str | None:
    """font-family 목록에 무료 글꼴 풀(fonts.yaml pool)의 글꼴이 있으면 그 이름. 굵기 접미사가 붙은 이름도 찾는다."""
    pool = {font_key(f["family"]): f["family"] for f in load_yaml("fonts.yaml").get("pool") or []}
    return next((pool[k] for fam in font_families(font_family) if (k := font_key(fam)) in pool), None)


# ───────────── 모양 ─────────────


def radius_grade(radius_px: float | None) -> RadiusGrade:
    r = _cfg()["radius"]
    v = radius_px or 0.0
    if v <= r["sharp_max_px"]:
        return RadiusGrade.SHARP
    if v <= r["soft_max_px"]:
        return RadiusGrade.SOFT
    return RadiusGrade.ROUND


def radius_px(value: str) -> float | None:
    """'8px', '8px 8px', '50%' 같은 토큰·계산값 → px. 퍼센트는 알 수 없어 둥근 것으로 본다."""
    v = (value or "").strip().split()
    if not v:
        return None
    if v[0].endswith("%"):
        return 999.0
    if v[0] == "0":
        return 0.0
    return px(v[0])


def shadow_grade(box_shadow: str) -> ShadowGrade:
    """가장 큰 그림자의 blur로 등급. 거의 투명한 그림자와 inset은 뺀다."""
    s = _cfg()["shadow"]
    blurs = []
    for sh in shadows(box_shadow or ""):
        o = oklch_raw(sh.color)
        if sh.inset or (o is not None and o[3] < s["min_alpha"]):
            continue
        blurs.append(sh.blur + max(sh.spread, 0))
    if not blurs:
        return ShadowGrade.NONE
    return ShadowGrade.LIGHT if max(blurs) < s["strong_blur_px"] else ShadowGrade.STRONG


def density_grade(vertical_padding_px: float | None) -> Density:
    d = _cfg()["density"]
    if vertical_padding_px is None:
        return Density.NORMAL
    if vertical_padding_px <= d["tight_max_px"]:
        return Density.TIGHT
    if vertical_padding_px >= d["loose_min_px"]:
        return Density.LOOSE
    return Density.NORMAL
