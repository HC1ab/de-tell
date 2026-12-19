"""S17 상투적 문구, 출처 없는 수치 → 고치지 않고 제안 데이터만 (7·8절).

검사기와 같은 사전·기준(signals.yaml S17)으로 문장을 찾아 CssPatch.suggestions에 남긴다. 패치 CSS는 만들지 않는다.
- 상투 문구: 걸린 표현과 문장, 구체적으로 바꾸라는 제안. alternatives(대안 문장)는 LLM 판정(use_llm)을 켜면 채운다
- 출처 없는 % 수치: 표시만 (출처를 붙이거나 빼라는 제안)
"""

from __future__ import annotations

from worker.contracts.tokens import Suggestion, SuggestionKind
from worker.rules.base import RuleContext, RuleOutput, rule
from worker.signals.s17_cliche_copy import _PERCENT, _SPLIT


@rule("S17")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    sp = ctx.signal_params
    phrases = [ph.lower() for ph in sp["phrases"]]
    markers = [m.lower() for m in sp["source_markers"]]
    for n in ctx.nodes():
        if not n.text:
            continue
        for sent in _SPLIT.split(n.text):
            sent = sent.strip()
            if len(sent) < sp["min_chars"]:
                continue
            low = sent.lower()
            phrase = next((ph for ph in phrases if ph in low), None)
            if phrase:
                out.suggestions.append(
                    Suggestion(
                        signal="S17",
                        kind=SuggestionKind.COPY,
                        selector=n.selector,
                        text=sent,
                        match=phrase,
                        message=f"'{phrase}'은(는) 어디서나 쓰는 표현입니다. 무엇이 어떻게 다른지 구체적인 사실로 바꿔 보세요",
                    )
                )
            num = _PERCENT.search(sent)
            if num and not any(m in low for m in markers):
                out.suggestions.append(
                    Suggestion(
                        signal="S17",
                        kind=SuggestionKind.UNSOURCED_NUMBER,
                        selector=n.selector,
                        text=sent,
                        match=num.group(),
                        message=f"'{num.group()}'의 출처나 기준이 없습니다. 출처를 붙이거나 빼는 것을 권합니다",
                    )
                )
    return out
