"""S09 가운데 히어로 + 제목 위 알약 배지 (P0 · 8점). 담당: #11

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 첫 화면 h1이 text-align: center이고, h1 직전 형제가 30자 이하 텍스트에 border-radius ≥ 높이/2
강도: 0 또는 1 (배지 없으면 0.5)

- '직전 형제'는 h1 바로 앞 요소와 그 하위에서 찾는다. h1이 감싸는 div 안 첫 요소면 부모의 직전 형제를 본다 (2단계까지).
- 배지는 배경이나 테두리가 있는 알약 모양(높이 60px 이하)이어야 한다.
"""

from worker.collector.schema import StyleNode
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.utils.color import is_visible
from worker.utils.css import px, radius

_BADGE_MAX_H = 60


def _is_pill(ctx: CheckContext, n: StyleNode, max_text: int) -> bool:
    text = ctx.text(n).strip()
    if not (0 < len(text) <= max_text) or not (0 < n.bbox.h <= _BADGE_MAX_H):
        return False
    r = radius(n)
    if r is None or r < n.bbox.h / 2 - 1:
        return False
    s = n.styles
    has_bg = (
        is_visible(s.get("background-color", "transparent")) or s.get("background-image", "none") != "none"
    )
    has_border = (px(s.get("border-top-width", "0px")) or 0) > 0
    return has_bg or has_border


def _badge_before(ctx: CheckContext, h1: StyleNode, max_text: int) -> StyleNode | None:
    node = h1
    for _ in range(3):  # h1 → 부모 → 조부모
        if node.parent is None:
            return None
        siblings = ctx.children(ctx.tree.nodes[node.parent])
        idx = next((i for i, s in enumerate(siblings) if s.id == node.id), 0)
        if idx > 0:
            prev = siblings[idx - 1]
            return next((n for n in [prev, *ctx.descendants(prev)] if _is_pill(ctx, n, max_text)), None)
        node = ctx.tree.nodes[node.parent]
    return None


@register("S09")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    h1 = next((n for n in ctx.nodes() if n.tag == "h1" and n.bbox.y < ctx.viewport.height), None)
    if h1 is None or h1.styles.get("text-align") not in ("center", "-webkit-center"):
        return SignalResult(strength=0)
    badge = _badge_before(ctx, h1, p["badge_text_max"])
    if badge:
        return SignalResult(
            strength=1,
            selectors=[h1.selector, badge.selector],
            note=f"첫 화면 제목이 가운데 정렬이고 위에 알약 배지 '{ctx.text(badge).strip()}'",
        )
    return SignalResult(
        strength=p["no_badge_strength"],
        selectors=[h1.selector],
        note="첫 화면 제목이 가운데 정렬 (배지 없음)",
    )
