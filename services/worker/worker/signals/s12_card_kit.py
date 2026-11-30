"""S12 같은 모서리 카드 키트 (P1 · 6점). 담당: #11

판정 (14.5절, 임계값은 ctx.params = config/signals.yaml): 둥근 카드의 same_ratio_min 이상이 같은 border-radius
강도: 같은 모서리를 쓰는 비율

- 카드는 ctx.cards() 중 card_min_w × card_min_h 이상이고 모서리가 둥근 것만 센다. 각진 상자(섹션·표)와
  완전 알약(버튼·배지)은 카드 키트가 아니다. 버튼·입력창까지 세면 비율이 묽어져 사람이 본 키트를 못 잡았다 (#23)
- 14.5절은 '같은 모서리 + 같은 그림자'지만, 라벨에서 사람은 그림자 없이 테두리만 같은 카드도 키트로 봤다 (#23).
  그래서 모서리로만 묶고, 그림자까지 같으면 메모에 적는다
- 둥근 카드가 min_cards개 미만이면 판정하지 않는다
- 키트 모서리가 kit_radius_min보다 작으면(6~8px) 보지 않는다. 사람은 작은 모서리를 같은 키트로 느끼지 않았다 (#23)
"""

from collections import Counter

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.utils.color import is_visible
from worker.utils.css import radius, shadows


def _shadow_key(value: str) -> tuple:
    """보이는 그림자 층만 남긴다. Tailwind는 ring용 투명 층(rgba(0,0,0,0) 0 0 0 0)을 앞에 붙인다."""
    return tuple(s for s in shadows(value) if is_visible(s.color))


@register("S12")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    cards = [
        n
        for n in ctx.cards()
        if n.bbox.w >= p["card_min_w"]
        and n.bbox.h >= p["card_min_h"]
        and 0 < (radius(n) or 0) < n.bbox.h / 2 - 1
    ]
    if len(cards) < p["min_cards"]:
        return SignalResult(strength=0)
    r_of = {n.id: round(radius(n) or 0) for n in cards}
    r, count = Counter(r_of.values()).most_common(1)[0]
    ratio = count / len(cards)
    if ratio < p["same_ratio_min"] or r < p["kit_radius_min"]:
        return SignalResult(strength=0)
    kit = [n for n in cards if r_of[n.id] == r]
    kinds = {_shadow_key(n.styles.get("box-shadow", "none")) for n in kit}
    same_shadow = len(kinds) == 1 and kinds != {()}
    return SignalResult(
        strength=ratio,
        selectors=[n.selector for n in kit],
        note=f"둥근 카드 {len(cards)}개 중 {count}개가 모서리 {r}px"
        + (" (그림자도 같음)" if same_shadow else ""),
    )
