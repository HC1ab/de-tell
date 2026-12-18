"""스타일 프리셋 범위와 추천 (PRD 10.1, 14.7절, FR-09). 담당: #17

- 범위 정의는 config/presets.yaml
- 프리셋을 고르지 않으면 recommend()의 1순위를 쓴다. 규칙: 업종 키워드 + 원본 팔레트 온도
- in_range()는 planner(#26)가 LLM 결과를 범위로 검사할 때, 다양성 가드(#42)가 다시 뽑을 범위를 알 때 쓴다
- '원본 강조색 ±N°'(relative) 프리셋은 원본 브랜드색을 살리려는 것이다. 원본 강조색이 보라·인디고(S01)면
  살릴 브랜드색이 아니라 AI 기본값이므로 기준을 두지 않는다 (accent_anchor). 그러지 않으면 'S01을 없애라'와
  '보라 근처에 머물러라'가 부딪혀 모든 안이 버려진다 (#40, 12/18 측정)
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pydantic import BaseModel, Field

from worker.collector.schema import StyleTree
from worker.contracts.selection import Preset
from worker.contracts.style import Density, FontClass, RadiusGrade, ShadowGrade, StyleVector, Temperature
from worker.utils.color import hue_in
from worker.utils.config import load_yaml
from worker.utils.palette import tree_palette
from worker.utils.style_axes import hue_distance, palette_temperature

_TEXT_TAGS = ("title", "h1", "h2")


class HueRange(BaseModel):
    relative: float | None = Field(None, description="원본 강조색 ±N°")
    ranges: list[tuple[float, float]] = Field(
        default_factory=list, description="절대 범위 (lo > hi면 360을 감쌈)"
    )
    any: bool = False

    def contains(self, hue: float, original_hue: float | None = None) -> bool:
        if self.any:
            return True
        if self.relative is not None:
            return original_hue is None or hue_distance(hue, original_hue) <= self.relative
        return any((lo <= hue <= hi) if lo <= hi else (hue >= lo or hue <= hi) for lo, hi in self.ranges)


def accent_anchor(original_accent: str | None, original_hue: float | None) -> float | None:
    """relative 범위의 기준 색상각. 원본 강조색이 없거나 보라·인디고(S01 판정 기준)면 None (기준 없음)."""
    if original_accent is None or original_hue is None:
        return None
    p = load_yaml("signals.yaml")["signals"]["S01"]["params"]
    if hue_in(original_accent, p["hue_min"], p["hue_max"], p["chroma_min"]):
        return None
    return original_hue


class PresetRange(BaseModel):
    id: Preset
    name: str
    description: str = ""
    accent_hue: HueRange
    temperature: list[Temperature]
    font_class: list[FontClass]
    radius: list[RadiusGrade]
    shadow: list[ShadowGrade]
    density: list[Density]
    industries: list[str] = Field(default_factory=list)

    def allowed_hues(self, original_hue: float | None) -> list[tuple[float, float]] | None:
        """강조색이 들어가야 할 색상각 구간. None이면 제한 없음."""
        if self.accent_hue.any or (self.accent_hue.relative is not None and original_hue is None):
            return None
        if self.accent_hue.relative is not None:
            r = self.accent_hue.relative
            return [((original_hue - r) % 360, (original_hue + r) % 360)]
        return list(self.accent_hue.ranges)

    def violations(self, v: StyleVector, original_hue: float | None = None) -> list[str]:
        """범위를 벗어난 축 이름. 비어 있으면 범위 안."""
        out = []
        if not self.accent_hue.contains(v.accent_hue, original_hue):
            out.append("accent_hue")
        for axis in ("temperature", "font_class", "radius", "shadow", "density"):
            if getattr(v, axis) not in getattr(self, axis):
                out.append(axis)
        return out


def load_presets() -> dict[Preset, PresetRange]:
    raw = load_yaml("presets.yaml")["presets"]
    return {Preset(pid): PresetRange(id=pid, **spec) for pid, spec in raw.items()}


def keyword_in(keyword: str, text: str) -> bool:
    """업종 키워드가 글에 있는가. 영문은 단어 단위로 ('AI'가 'domain'에 걸리지 않게),
    한글은 조사가 붙으므로 부분 문자열로 본다."""
    kw = keyword.lower()
    if kw.isascii():
        return re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", text) is not None
    return kw in text


@dataclass
class Recommendation:
    preset: PresetRange
    score: float
    reasons: list[str]


def page_keywords_text(tree: StyleTree) -> str:
    """업종 추정에 쓰는 글: 페이지 제목과 h1·h2 텍스트."""
    parts = [tree.page.title] + [n.text for n in tree.nodes if n.tag in _TEXT_TAGS and n.visible and n.text]
    return " ".join(parts).lower()


def recommend(text: str, temperature: Temperature) -> list[Recommendation]:
    """추천 순위 (1순위가 맨 앞). text는 업종 추정용 글 (제목·h1 등), temperature는 원본 팔레트 온도."""
    cfg = load_yaml("presets.yaml")["recommend"]
    presets = load_presets()
    order = {Preset(p): i for i, p in enumerate(cfg["default_order"])}
    text = text.lower()
    out = []
    for p in presets.values():
        score, reasons = 0.0, []
        hits = [kw for kw in p.industries if keyword_in(kw, text)]
        if hits:
            score += cfg["industry_weight"]
            reasons.append(f"업종 키워드: {', '.join(hits[:3])}")
        if temperature in p.temperature:
            score += cfg["temperature_weight"]
            reasons.append(f"원본 팔레트 온도({temperature.value})와 맞음")
        out.append(Recommendation(preset=p, score=score, reasons=reasons))
    out.sort(key=lambda r: (-r.score, order.get(r.preset.id, len(order))))
    return out


def recommend_for_tree(tree: StyleTree) -> list[Recommendation]:
    palette = tree_palette(tree)
    temp = palette_temperature((e.hex, e.area) for e in palette)
    return recommend(page_keywords_text(tree), temp)
