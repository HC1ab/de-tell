"""S06 템플릿화된 제목 글꼴 → 같은 분류의 다른 무료 글꼴로 (8절).

토큰 계획이 제목 글꼴을 이미 바꿨으면 그대로 둔다. 원본과 폭이 비슷한 글꼴을 고르고, line-height가 normal이면 원래 줄 높이 비율을 적는다 (rules/fonts.py).
"""

from __future__ import annotations

from collections import defaultdict

from worker.rules.base import Decl, RuleContext, RuleOutput, rule
from worker.rules.fonts import font_value, imports, line_height_ratio, measure, pick
from worker.signals.fonts import font_of
from worker.utils.style_axes import font_class


@rule("S06")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    by_font = defaultdict(list)
    for h in ctx.evidence():
        if not ctx.changed(h.selector, "font-family"):
            by_font[font_of(h)].append(h)
    values = []
    for font, hs in by_font.items():
        cls = font_class(hs[0].styles.get("font-family", font))
        width, hangul = measure(hs, ctx.check.text)
        family = pick(cls, width, hangul)
        if family is None:
            continue
        value = font_value(family, cls)
        values.append(value)
        lh = line_height_ratio(hs, ctx.check.text)
        for h in hs:
            out.decls.append(Decl(h.selector, "font-family", value, before=h.styles.get("font-family", "")))
            if lh and h.styles.get("line-height") == "normal":
                out.decls.append(Decl(h.selector, "line-height", f"{lh:g}", before="normal"))
    out.imports = imports(values)
    return out
