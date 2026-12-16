"""S03 색 있는 글로우·글래스 카드 (P1 · 6점). 담당: #16

판정: box-shadow 색의 C ≥ 0.05·L ≥ 0.52이고 blur ≥ 16px, 또는 backdrop-filter: blur에 배경 알파 < 0.8
강도: 해당 카드 비율

- 어두운 색 그림자(남색·갈색 L < 0.52)는 번지는 빛이 아니라 색 섞인 그림자로 본다 (#23 라벨 비교)
- 배경이 거의 불투명하면(알파 ≥ 0.8) 블러가 있어도 뒤가 비치지 않아 유리가 아니다 (고정 헤더 등)

카드형 요소는 14.5절 정의(배경색이나 테두리·그림자가 있고 자식이 2개 이상)에서 화면 폭 띠를 뺀 것.
"""

import re

from worker.collector.schema import StyleNode
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.utils.color import is_chromatic, parse, to_oklch
from worker.utils.css import is_card_like, shadows

_BLUR = re.compile(r"blur\((\d+(?:\.\d+)?)px\)")
_BAND_RATIO = 0.9  # PR #66의 CheckContext.cards()와 같은 기준. 머지되면 ctx.cards()로 바꾼다


def _cards(ctx: CheckContext) -> list[StyleNode]:
    nodes = list(ctx.nodes())
    child_count: dict[int, int] = {}
    for n in nodes:
        if n.parent is not None:
            child_count[n.parent] = child_count.get(n.parent, 0) + 1
    max_w = ctx.tree.page.viewport.width * _BAND_RATIO
    return [n for n in nodes if n.bbox.w < max_w and is_card_like(n, child_count.get(n.id, 0))]


def _has_glow(styles: dict[str, str], chroma_min: float, blur_min: float, light_min: float) -> bool:
    for s in shadows(styles.get("box-shadow", "")):
        o = to_oklch(s.color)
        if s.blur >= blur_min and is_chromatic(s.color, chroma_min) and o and o.l >= light_min:
            return True
    return False


def _has_glass(styles: dict[str, str], bg_alpha_max: float) -> bool:
    if not any(float(v) > 0 for v in _BLUR.findall(styles.get("backdrop-filter", ""))):
        return False
    bg = parse(styles.get("background-color", "transparent"))
    return bg is None or bg.alpha() < bg_alpha_max


@register("S03")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    chroma_min, blur_min, light_min = (
        p["shadow_chroma_min"],
        p["shadow_blur_min_px"],
        p["shadow_lightness_min"],
    )

    cards = _cards(ctx)
    if not cards:
        return SignalResult(strength=0.0)
    glow = [n for n in cards if _has_glow(n.styles, chroma_min, blur_min, light_min)]
    glass = [n for n in cards if _has_glass(n.styles, p["glass_bg_alpha_max"]) and n not in glow]
    hits = glow + glass
    if not hits:
        return SignalResult(strength=0.0)
    note = f"카드 {len(cards)}개 중 색 글로우 {len(glow)}개, 글래스 {len(glass)}개"
    return SignalResult(strength=len(hits) / len(cards), selectors=[n.selector for n in hits], note=note)
