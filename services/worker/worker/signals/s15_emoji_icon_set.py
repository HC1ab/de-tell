"""S15 이모지 아이콘, 한 가지 기본 아이콘 세트 (P2 · 3점). 담당: #12

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): nav·제목·카드 아이콘에 이모지 문자, 또는 svg의 class가 한 아이콘 세트(예: lucide)만
강도: 해당 아이콘 비율

- 아이콘 = 한 변 icon_max_px 이하인 svg·img + 이모지 아이콘
- 이모지 아이콘 = 텍스트가 이모지뿐인 요소, 또는 nav·제목 안에서 이모지로 시작하는 텍스트
- svg 아이콘의 set_share_min 이상이 icon_set_class_prefixes 중 한 세트면 그 세트 svg 전부를 해당으로 센다
"""

import re
from collections import Counter

from worker.collector.schema import StyleNode
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register

_EMOJI = "\U0001f300-\U0001faff☀-➿\U0001f000-\U0001f2ff⭐⭕"
_ONLY_EMOJI = re.compile(rf"^[{_EMOJI}️‍\s]+$")
_STARTS_EMOJI = re.compile(rf"^[{_EMOJI}]")
_TEXT_ICON_ZONE = {"nav", "h1", "h2", "h3", "h4", "h5", "h6"}


def _emoji_icon(ctx: CheckContext, n: StyleNode) -> bool:
    t = n.text.strip()
    if not t:
        return False
    if _ONLY_EMOJI.match(t):
        return True
    in_zone = n.tag in _TEXT_ICON_ZONE or any(a.tag in _TEXT_ICON_ZONE for a in ctx.ancestors(n))
    return in_zone and bool(_STARTS_EMOJI.match(t))


def _icon_set(n: StyleNode, prefixes: list[str]) -> str | None:
    for cls in n.attrs.get("class", "").split():
        for pre in prefixes:
            if cls.lower().startswith(pre):
                return pre
    return None


@register("S15")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    nodes = list(ctx.nodes())
    small = [n for n in nodes if n.tag in ("svg", "img") and 0 < max(n.bbox.w, n.bbox.h) <= p["icon_max_px"]]
    svgs = [n for n in small if n.tag == "svg"]
    emojis = [n for n in nodes if _emoji_icon(ctx, n)]
    total = len(small) + len(emojis)
    if total == 0:
        return SignalResult(strength=0)

    hits = list(emojis)
    notes = [f"이모지 아이콘 {len(emojis)}개"] if emojis else []
    sets = Counter(s for n in svgs if (s := _icon_set(n, p["icon_set_class_prefixes"])))
    if sets:
        name, count = sets.most_common(1)[0]
        if count / len(svgs) >= p["set_share_min"]:
            hits += [n for n in svgs if _icon_set(n, p["icon_set_class_prefixes"]) == name]
            notes.append(f"svg 아이콘 {len(svgs)}개 중 {count}개가 {name.rstrip('-')} 세트")
    if not hits:
        return SignalResult(strength=0)
    return SignalResult(
        strength=len(hits) / total, selectors=[n.selector for n in hits], note=", ".join(notes)
    )
