"""S17 상투적 문구, 출처 없는 수치 (P1 · 5점). 담당: #12

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 상투 문구 사전 일치 + LLM 판정, 출처 없는 % 수치. LLM 실패 시 사전 판정만
강도: 해당 문장 비율, 상한 1

- 문장: 보이는 요소의 자기 텍스트를 마침표·물음표·느낌표로 나눈 것 중 min_chars자 이상
- 해당 문장: phrases 중 하나를 포함하거나(대소문자 무시), 같은 문장에 source_markers 없이 'N%'가 있는 문장
- 강도 = (해당 문장 / 전체 문장) / full_strength_ratio, 상한 1
- LLM 판정은 아직 없다 (use_llm: false). LLM 클라이언트(#26)가 생기면 사전 판정 결과에 더한다
"""

import re

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register

_SPLIT = re.compile(r"(?<=[.!?。])\s+")
_PERCENT = re.compile(r"\d+(?:\.\d+)?\s*%")


@register("S17")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    phrases = [ph.lower() for ph in p["phrases"]]
    markers = [m.lower() for m in p["source_markers"]]
    total, hits, selectors, found = 0, 0, [], []
    for n in ctx.nodes():
        if not n.text:
            continue
        for sent in _SPLIT.split(n.text):
            if len(sent.strip()) < p["min_chars"]:
                continue
            total += 1
            phrase = next((ph for ph in phrases if ph in sent.lower()), None)
            unsourced = _PERCENT.search(sent) and not any(m in sent.lower() for m in markers)
            if phrase or unsourced:
                hits += 1
                found.append(phrase or _PERCENT.search(sent).group())
                if n.selector not in selectors:
                    selectors.append(n.selector)
    if total == 0 or hits == 0:
        return SignalResult(strength=0)
    strength = min(1.0, hits / total / p["full_strength_ratio"])
    shown = ", ".join(dict.fromkeys(found))
    return SignalResult(strength=strength, selectors=selectors, note=f"문장 {total}개 중 {hits}개: {shown}")
