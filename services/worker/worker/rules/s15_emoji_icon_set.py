"""S15 이모지 아이콘, 한 가지 기본 아이콘 세트 → 아이콘 색·선 굵기 통일, 이모지 교체는 제안만 (8절, 완화만).

- 한 세트 svg 아이콘: 선 굵기를 stroke_width로, 색을 그 아이콘들이 가장 많이 쓰는 색 하나로 맞춘다
- 이모지는 글자라 바꾸지 않는다 (7절). 교체 제안만 남긴다
검사기는 아이콘 세트를 class 이름으로 판정해서, CSS로 다듬어도 강도는 그대로다 (완화 묶음이라 재진단 대상 아님).
"""

from __future__ import annotations

from collections import Counter

from worker.contracts.tokens import Suggestion, SuggestionKind
from worker.rules.base import Decl, RuleContext, RuleOutput, rule


@rule("S15")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    nodes = ctx.evidence()
    svgs = [n for n in nodes if n.tag == "svg"]
    common = Counter(n.styles.get("color", "") for n in svgs).most_common(1)
    color = common[0][0] if common else ""
    for n in svgs:
        s = n.styles
        out.decls.append(
            Decl(
                n.selector,
                "stroke-width",
                f"{ctx.params['stroke_width']:g}",
                before=s.get("stroke-width", ""),
            )
        )
        if color and s.get("color") != color:
            out.decls.append(Decl(n.selector, "color", color, before=s.get("color", "")))
    for n in nodes:
        if n.tag == "svg":
            continue
        out.suggestions.append(
            Suggestion(
                signal="S15",
                kind=SuggestionKind.EMOJI,
                selector=n.selector,
                text=n.text.strip(),
                message="이모지를 아이콘으로 쓰면 기본값처럼 보입니다. 사이트에 맞는 그림이나 글자로 바꾸는 것을 권합니다",
            )
        )
    return out
