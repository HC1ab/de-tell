"""S14 순서 없는 01·02·03 번호, 통계 배너 → 번호는 보이지 않게, 통계 배너는 제안만 (8절, 완화만).

번호는 글자색·채움을 투명으로 해서 '보이지 않게만' 한다. 자리를 그대로 두어 배치가 흔들리지 않고,
글자는 DOM과 접근성 트리에 남는다(화면 낭독기는 읽는다, aria 보존). display·visibility로 숨기면 낭독기에서도 빠진다.
"""

from __future__ import annotations

from worker.contracts.tokens import Suggestion, SuggestionKind
from worker.rules.base import Decl, RuleContext, RuleOutput, rule
from worker.signals.s14_numbers_stats import _stat_row, _steps


@rule("S14")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    sp = ctx.signal_params
    for n in _steps(ctx.check, sp["step_font_min_px"]):
        s = n.styles
        out.decls += [
            Decl(n.selector, "color", "transparent", before=s.get("color", "")),
            Decl(
                n.selector,
                "-webkit-text-fill-color",
                "transparent",
                before=s.get("-webkit-text-fill-color", ""),
            ),
        ]
    row = _stat_row(ctx.check, sp)
    if row:
        out.suggestions.append(
            Suggestion(
                signal="S14",
                kind=SuggestionKind.STAT_BANNER,
                selector=row[0].selector,
                text=" / ".join(ctx.check.text(n).strip() for n in row),
                message=f"큰 숫자 {len(row)}개를 나란히 둔 통계 배너는 흔한 틀입니다. 숫자의 출처를 밝히거나 본문 문장 속에 녹이는 것을 권합니다",
            )
        )
    return out
