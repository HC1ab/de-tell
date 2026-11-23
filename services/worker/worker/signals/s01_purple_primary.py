"""S01 보라·인디고 주색 (P0 · 10점). 담당: #16

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 주요 버튼·링크·강조 배경색의 OKLCH 색상각 270~310°, 채도 C ≥ 0.08
강도: 해당 색을 쓰는 상호작용 요소 비율

- 후보: 버튼·링크(배경색·글자색·테두리색·그라데이션 색)와 유채색 배경을 깐 강조 요소(배지·띠 등)
- 강도 = 보라·인디고 후보 수 / 후보 수

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.collector.schema import StyleNode
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.utils.color import hue_in, is_chromatic
from worker.utils.css import gradient_colors, is_interactive, px

_BORDER_SIDES = ("top", "right", "bottom", "left")


def _interactive_colors(node: StyleNode) -> list[str]:
    s = node.styles
    colors = [s.get("background-color", ""), s.get("color", "")]
    colors += gradient_colors(s.get("background-image", ""))
    for side in _BORDER_SIDES:
        if (px(s.get(f"border-{side}-width", "0px")) or 0) > 0 and s.get(f"border-{side}-style") != "none":
            colors.append(s.get(f"border-{side}-color", ""))
    return [c for c in colors if c]


def _accent_colors(node: StyleNode, min_chroma: float) -> list[str]:
    """버튼·링크가 아닌 요소는 유채색 배경(단색·그라데이션)을 깐 경우만 강조 요소로 본다."""
    s = node.styles
    colors = [s.get("background-color", "")] + gradient_colors(s.get("background-image", ""))
    return [c for c in colors if c and is_chromatic(c, min_chroma)]


@register("S01")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    lo, hi, c_min = p["hue_min"], p["hue_max"], p["chroma_min"]
    accent_c_min = p["accent_chroma_min"]

    def purple(color: str) -> bool:
        return is_chromatic(color, c_min) and hue_in(color, lo, hi)  # 투명색 제외

    candidates = 0
    hits: list[StyleNode] = []
    buttons = accents = 0
    for n in ctx.nodes():
        if is_interactive(n):
            colors = _interactive_colors(n)
            buttons += 1
        else:
            colors = _accent_colors(n, accent_c_min)
            if not colors:
                continue
            accents += 1
        candidates += 1
        if any(purple(c) for c in colors):
            hits.append(n)

    if not candidates or not hits:
        return SignalResult(strength=0.0)
    hit_buttons = sum(1 for n in hits if is_interactive(n))
    hit_accents = len(hits) - hit_buttons
    note = f"버튼·링크 {buttons}개 중 {hit_buttons}개, 강조 배경 {accents}개 중 {hit_accents}개가 보라·인디고"
    return SignalResult(strength=len(hits) / candidates, selectors=[n.selector for n in hits], note=note)
