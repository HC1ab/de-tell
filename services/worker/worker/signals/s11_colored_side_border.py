"""S11 카드 위·왼쪽 색 테두리 (P1 · 6점). 담당: #11

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): border-left 또는 border-top 너비 ≥ 2px, 유채색(C ≥ 0.05), 나머지 변은 테두리 없음
강도: 해당 카드 비율

'나머지 변은 테두리 없음'은 1px 이하로 본다 (Tailwind `border border-l-4` 패턴이 흔해서).
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.utils.color import is_chromatic
from worker.utils.css import px

_SIDES = ("top", "right", "bottom", "left")


def _width(styles: dict, side: str) -> float:
    if styles.get(f"border-{side}-style", "none") in ("none", "hidden"):
        return 0
    return px(styles.get(f"border-{side}-width", "0px")) or 0


@register("S11")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    cards = ctx.cards()
    hits = []
    for n in cards:
        s = n.styles
        for accent in ("left", "top"):
            w = _width(s, accent)
            others = [_width(s, o) for o in _SIDES if o != accent]
            if (
                w >= p["border_width_min_px"]
                and all(o <= 1 for o in others)
                and is_chromatic(s.get(f"border-{accent}-color", ""), p["chroma_min"])
            ):
                hits.append(n)
                break
    if not cards or not hits:
        return SignalResult(strength=0)
    return SignalResult(
        strength=len(hits) / len(cards),
        selectors=[n.selector for n in hits],
        note=f"카드 {len(cards)}개 중 {len(hits)}개에 한쪽 색 테두리",
    )
