"""S08 대문자 라벨·제목 위 눈썹 라벨 → 대문자 변환과 넓은 자간을 풀고, 라벨 삭제는 제안만 (8절).

라벨을 지우면 문구가 바뀌므로(7절) CSS로 숨기지 않는다. 제목 위 눈썹 라벨은 suggestions에 '삭제 제안'으로 남긴다.
"""

from __future__ import annotations

from worker.contracts.tokens import Suggestion, SuggestionKind
from worker.rules.base import Decl, RuleContext, RuleOutput, rule
from worker.signals.fonts import headings
from worker.signals.s08_eyebrow_label import _eyebrow, _uppercase_label


@rule("S08")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    sp = ctx.signal_params
    for n in ctx.nodes():
        if _uppercase_label(n, sp):
            out.decls += [
                Decl(n.selector, "text-transform", "none", before=n.styles.get("text-transform", "")),
                Decl(n.selector, "letter-spacing", ctx.params["letter_spacing"], before=n.styles.get("letter-spacing", "")),
            ]  # fmt: skip
    for h in headings(ctx.check):
        label = _eyebrow(ctx.check, h, sp)
        if label is None:
            continue
        text = ctx.check.text(label).strip()
        out.suggestions.append(
            Suggestion(
                signal="S08",
                kind=SuggestionKind.REMOVE_LABEL,
                selector=label.selector,
                text=text,
                message=f"제목 '{ctx.check.text(h).strip()[:30]}' 위 라벨 '{text}'은(는) 빼도 뜻이 통합니다. 지우는 것을 권합니다",
            )
        )
    return out
