"""S05 기본 글꼴만 사용 → 제목·본문 글꼴을 무료 글꼴 풀에서 뚜렷이 다르게 (8절, 14.6절).

- 토큰 계획이 글꼴을 이미 바꿨으면 그 글꼴을 나머지 제목·본문에도 쓴다 (토큰이 묶지 못한 요소)
- 아니면 fonts.yaml pool에서 원본과 폭이 비슷한 글꼴을 고른다. 본문은 body_class, 제목은 본문 분류와
  다른 분류(heading_class_for_body)로 골라 둘을 뚜렷이 나눈다
- 1회차: 기본 글꼴을 쓰는 제목(h1~h3)·본문 요소에만. 2회차부터: h4~h6과 body에도 (상속으로 나머지까지)
- line-height가 normal인 요소는 원래 줄 높이 비율을 적어 높이를 지킨다 (rules/fonts.py)
- 글자 크기는 바꾸지 않는다 (크기 위계 순서와 배치를 지키려고). 타입 스케일은 토큰 계획 몫이다
"""

from __future__ import annotations

from collections import Counter

from worker.collector.schema import StyleNode
from worker.contracts.style import FontClass
from worker.rules.base import Decl, RuleContext, RuleOutput, rule
from worker.rules.fonts import avoided, font_value, imports, line_height_ratio, measure, pick
from worker.signals.fonts import body_font, font_of, headings, in_list
from worker.utils.style_axes import font_class


def _token_font(ctx: RuleContext, nodes: list[StyleNode]) -> str | None:
    """패치가 이 요소들 중 일부의 글꼴을 이미 바꿨으면 그 값 (가장 많이 쓴 것)."""
    sels = {n.selector for n in nodes}
    vals = Counter(c.after for c in ctx.patch.changes if c.property == "font-family" and c.selector in sels)
    return vals.most_common(1)[0][0] if vals else None


@rule("S05")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    p = ctx.params
    defaults = avoided()
    tags = ("h1", "h2", "h3") if ctx.round == 1 else ("h1", "h2", "h3", "h4", "h5", "h6")
    hs = [h for h in headings(ctx.check, tags) if in_list(font_of(h) or "serif", defaults)]
    bfont, bnodes = body_font(ctx.check)
    bnodes = bnodes if in_list(bfont or "serif", defaults) else []
    if ctx.round > 1:
        bnodes += [n for n in ctx.nodes() if n.tag == "body" and in_list(font_of(n) or "serif", defaults)]

    body_value = _token_font(ctx, bnodes) if bnodes else None
    if bnodes and body_value is None:
        width, hangul = measure(bnodes, ctx.check.text)
        family = pick(FontClass(p["body_class"]), width, hangul)
        body_value = font_value(family, FontClass(p["body_class"])) if family else None
    body_cls = font_class(body_value or bfont or "sans-serif")

    head_value = _token_font(ctx, hs) if hs else None
    if hs and head_value is None:
        cls = FontClass(p["heading_class_for_body"][body_cls.value])
        width, hangul = measure(hs, ctx.check.text)
        exclude = [body_value.split(",")[0].strip('"')] if body_value else []
        family = pick(cls, width, hangul, exclude)
        head_value = font_value(family, cls) if family else None

    for nodes, value in ((hs, head_value), (bnodes, body_value)):
        if not value:
            continue
        lh = line_height_ratio(nodes, ctx.check.text)
        for n in nodes:
            out.decls.append(Decl(n.selector, "font-family", value, before=n.styles.get("font-family", "")))
            if lh and n.styles.get("line-height") == "normal":
                out.decls.append(Decl(n.selector, "line-height", f"{lh:g}", before="normal"))
    out.imports = imports([v for v in (head_value, body_value) if v])
    return out
