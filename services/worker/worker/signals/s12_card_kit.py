"""S12 같은 모서리·같은 그림자 카드 키트 (P1 · 6점). 담당: #11

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 카드형 요소의 80% 이상이 같은 border-radius와 같은 box-shadow
강도: 같은 값을 쓰는 비율

모서리가 각진(0px) 카드끼리 같은 것은 키트로 보지 않는다. 카드가 3개 미만이면 판정하지 않는다.
"""

from collections import Counter

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.utils.color import is_visible
from worker.utils.css import radius, shadows

_MIN_CARDS = 3


def _shadow_key(value: str) -> tuple:
    """보이는 그림자 층만 남긴다. Tailwind는 ring용 투명 층(rgba(0,0,0,0) 0 0 0 0)을 앞에 붙인다."""
    return tuple(s for s in shadows(value) if is_visible(s.color))


@register("S12")
def check(ctx: CheckContext) -> SignalResult:
    cards = ctx.cards()
    if len(cards) < _MIN_CARDS:
        return SignalResult(strength=0)
    key = {n.id: (round(radius(n) or 0), _shadow_key(n.styles.get("box-shadow", "none"))) for n in cards}
    (r, shadow), count = Counter(key.values()).most_common(1)[0]
    ratio = count / len(cards)
    if r == 0 or ratio < ctx.params["same_ratio_min"]:
        return SignalResult(strength=0)
    return SignalResult(
        strength=ratio,
        selectors=[n.selector for n in cards if key[n.id] == (r, shadow)],
        note=f"카드 {len(cards)}개 중 {count}개가 모서리 {r}px·같은 그림자",
    )
