"""S10 아이콘 얹은 같은 카드 3~4열 (P0 · 8점). 담당: #11

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 너비가 ±5% 같은 형제 3~4개, 각각 위쪽에 svg·img 아이콘 + 제목 + 문단
강도: 해당 그룹 수 / 카드형 그룹 수

- 카드형 그룹: 첫 줄에 너비가 같은 형제가 3~4개이고, 각 형제 안에 텍스트 요소가 2개 이상인 묶음 (6개 = 3열 × 2줄도 한 그룹)
- 아이콘: 한 변 8~96px인 svg·img. 제목(h2~h6 또는 굵기 600 이상)보다 위에 있어야 한다
- 완화된 그룹(카드 하나만 배경·테두리·그림자가 다르고 나머지는 같음)은 mitigated_strength만큼만 센다 (15절, 재진단 게이트 #37)
"""

from collections import Counter

from worker.collector.schema import StyleNode
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.utils.color import is_visible, to_hex
from worker.utils.css import px, shadows

_ICON_MIN, _ICON_MAX = 8, 96
_HEADINGS = {"h2", "h3", "h4", "h5", "h6"}


def _is_heading(n: StyleNode) -> bool:
    if not n.text:
        return False
    return n.tag in _HEADINGS or int(n.styles.get("font-weight", "400") or 400) >= 600


def _icon_card(ctx: CheckContext, card: StyleNode) -> bool:
    desc = list(ctx.descendants(card))
    icons = [d for d in desc if d.tag in ("svg", "img") and _ICON_MIN <= max(d.bbox.w, d.bbox.h) <= _ICON_MAX]
    heading = next((d for d in desc if _is_heading(d)), None)
    if not icons or heading is None:
        return False
    has_para = any(d.text and d.id != heading.id and d.bbox.y > heading.bbox.y for d in desc)
    icon_above = any(i.bbox.y + i.bbox.h <= heading.bbox.y + 2 for i in icons)
    return has_para and icon_above


def _look(n: StyleNode) -> tuple:
    s = n.styles
    border = max(
        (px(s.get(f"border-{side}-width", "0px")) or 0) for side in ("top", "right", "bottom", "left")
    )
    shadow = tuple(x for x in shadows(s.get("box-shadow", "none")) if is_visible(x.color))
    return (
        to_hex(s.get("background-color", "")) if is_visible(s.get("background-color", "")) else None,
        border,
        shadow,
    )


def _one_emphasized(cards: list[StyleNode]) -> bool:
    """카드 하나만 겉모양이 다르고 나머지는 모두 같은가 (S10 완화 규칙 '카드 하나만 강조')."""
    looks = Counter(_look(c) for c in cards)
    return len(looks) == 2 and sorted(looks.values())[0] == 1


def _candidate(ctx: CheckContext, parent: StyleNode, p: dict) -> list[StyleNode] | None:
    rows = ctx.rows(parent)
    if not rows or not (p["min_cards"] <= len(rows[0]) <= p["max_cards"]):
        return None
    widths = [n.bbox.w for n in rows[0]]
    if min(widths) <= 0 or max(widths) / min(widths) - 1 > p["width_tolerance"]:
        return None
    cards = [n for row in rows for n in row]
    if any(sum(1 for d in ctx.descendants(c) if d.text) < 2 for c in cards):
        return None
    return cards


@register("S10")
def check(ctx: CheckContext) -> SignalResult:
    groups = [g for n in ctx.nodes() if (g := _candidate(ctx, n, ctx.params))]
    if not groups:
        return SignalResult(strength=0)
    hits = [g for g in groups if all(_icon_card(ctx, c) for c in g)]
    weight = sum(ctx.params["mitigated_strength"] if _one_emphasized(g) else 1.0 for g in hits)
    return SignalResult(
        strength=weight / len(groups),
        selectors=[c.selector for g in hits for c in g],
        note=f"카드형 그룹 {len(groups)}개 중 {len(hits)}개가 아이콘+제목+문단 카드 {', '.join(str(len(g)) for g in hits)}개"
        if hits
        else "",
    )
