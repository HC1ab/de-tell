"""S01 보라·인디고 주색 → 선택 색감·브랜드색으로 만든 주색으로 교체 (8절). 잠근 색이면 면적만 줄인다.

- 1회차: 진단 근거 요소(보라 버튼·링크·강조 배경)의 배경·글자·테두리·그라데이션 정지점 색을 바꾼다.
  토큰 치환이 이미 바꾼 속성은 건드리지 않는다. 새 색은 패치가 같은 색을 바꾼 값 > 새 주색
- 2회차부터: 근거 밖의 요소와 ::before·::after까지 보라 색을 찾아 바꾼다
- 배경색을 바꾼 버튼·링크는 :hover·:focus-visible 색을 함께 넣는다 (tokens/patch.py와 같은 방식)
- 잠근 색이 보라면 버튼은 그대로 두고, 넓은 강조 배경만 잠근 색을 바탕에 옅게 섞은 색으로 바꾼다
"""

from __future__ import annotations

from worker.collector.schema import StyleNode
from worker.rules.base import Decl, RuleContext, RuleOutput, mix, rule
from worker.tokens.patch import hover_color
from worker.utils.css import gradient_colors, has_gradient, is_interactive, px

_SIDES = ("top", "right", "bottom", "left")


def _color_props(n: StyleNode) -> list[str]:
    s = n.styles
    props = ["background-color"]
    if is_interactive(n):
        props.append("color")
        props += [
            f"border-{side}-color"
            for side in _SIDES
            if (px(s.get(f"border-{side}-width", "0px")) or 0) > 0 and s.get(f"border-{side}-style") != "none"
        ]
    return props


def _recolor_gradient(ctx: RuleContext, value: str) -> str | None:
    """그라데이션 안의 보라 정지점만 바꾼 background-image. 바꿀 게 없으면 None."""
    out = value
    for c in dict.fromkeys(gradient_colors(value)):
        if ctx.is_purple(c) and not ctx.is_locked_color(c):
            out = out.replace(c, ctx.recolor(c))
    return out if out != value else None


def _fix_node(ctx: RuleContext, n: StyleNode, out: RuleOutput) -> None:
    s = n.styles
    for prop in _color_props(n):
        v = s.get(prop, "")
        if not v or not ctx.is_purple(v):
            continue
        if ctx.is_locked_color(v):
            area = n.bbox.w * n.bbox.h
            if prop != "background-color" or is_interactive(n) or area < ctx.params["locked_area_min_px2"]:
                continue
            parent = ctx.tree.nodes[n.parent] if n.parent is not None else n
            new = mix(ctx.backdrop(parent), v, ctx.params["locked_tint"])
        else:
            new = ctx.recolor(v)
        out.decls.append(Decl(n.selector, prop, new, before=v))
        if prop == "background-color" and is_interactive(n):
            out.decls.append(Decl(n.selector, prop, hover_color(new), state=True))
    bi = s.get("background-image", "")
    if has_gradient(bi) and (new_bi := _recolor_gradient(ctx, bi)):
        out.decls.append(Decl(n.selector, "background-image", new_bi, before=bi))


def _fix_pseudo(ctx: RuleContext, n: StyleNode, out: RuleOutput) -> None:
    for name, ps in n.pseudo.items():
        v = ps.get("background-color", "")
        if v and ctx.is_purple(v) and not ctx.is_locked_color(v):
            out.decls.append(Decl(n.selector, "background-color", ctx.recolor(v), before=v, pseudo=name))
        bi = ps.get("background-image", "")
        if has_gradient(bi) and (new_bi := _recolor_gradient(ctx, bi)):
            out.decls.append(Decl(n.selector, "background-image", new_bi, before=bi, pseudo=name))


@rule("S01")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    nodes = ctx.evidence() if ctx.round == 1 else list(ctx.nodes())
    for n in nodes:
        _fix_node(ctx, n, out)
        if ctx.round > 1:
            _fix_pseudo(ctx, n, out)
    return out
