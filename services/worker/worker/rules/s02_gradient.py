"""S02 그라데이션 남용 → 글자는 단색, 배경은 그라데이션을 지우고 단색으로 (8절).

- 글자 그라데이션(background-clip: text): 정지점 하나의 색(보라면 새 주색)을 글자색으로 하고 배경 이미지를 지운다
- 배경 그라데이션: 그라데이션 층만 지우고(url() 그림 층은 남긴다) 정지점 하나를 배경색으로 깐다.
  같은 색상 안의 명도 차만 남기는 방법도 있지만, 유채색 그라데이션은 검사기가 그대로 다시 잡는다
- ::before·::after의 장식 그라데이션도 지운다
- 2회차부터: 근거 밖의 요소까지 같은 기준으로 찾는다
"""

from __future__ import annotations

from worker.collector.schema import StyleNode
from worker.rules.base import Decl, RuleContext, RuleOutput, rule
from worker.utils.color import is_chromatic
from worker.utils.css import gradient_colors, has_gradient, split_top_level


def _without_gradients(value: str) -> str:
    layers = [layer for layer in split_top_level(value) if not has_gradient(layer)]
    return ", ".join(layers) if layers else "none"


def _stop(ctx: RuleContext, value: str) -> str | None:
    stops = gradient_colors(value)
    if not stops:
        return None
    return stops[-1] if ctx.params["solid_stop"] == "last" else stops[0]


def _is_text_gradient(s: dict[str, str]) -> bool:
    clip = {s.get("background-clip", ""), s.get("-webkit-background-clip", "")}
    return "text" in clip and has_gradient(s.get("background-image", ""))


def _colored(value: str, min_chroma: float) -> bool:
    return any(is_chromatic(c, min_chroma) for c in gradient_colors(value))


def _fix_node(ctx: RuleContext, n: StyleNode, out: RuleOutput) -> None:
    s = n.styles
    bi = s.get("background-image", "")
    min_c = ctx.signal_params["gradient_chroma_min"]
    if _is_text_gradient(s):
        stop = _stop(ctx, bi)
        if stop:
            color = ctx.recolor(stop)
            out.decls += [
                Decl(n.selector, "background-image", _without_gradients(bi), before=bi),
                Decl(n.selector, "color", color, before=s.get("color", "")),
                Decl(
                    n.selector, "-webkit-text-fill-color", color, before=s.get("-webkit-text-fill-color", "")
                ),
            ]
    elif has_gradient(bi) and _colored(bi, min_c):
        stop = _stop(ctx, bi)
        out.decls.append(Decl(n.selector, "background-image", _without_gradients(bi), before=bi))
        if stop:
            bg = s.get("background-color", "")
            out.decls.append(Decl(n.selector, "background-color", ctx.recolor(stop), before=bg))
    for name, ps in n.pseudo.items():
        pbi = ps.get("background-image", "")
        if has_gradient(pbi) and _colored(pbi, min_c):
            out.decls.append(
                Decl(n.selector, "background-image", _without_gradients(pbi), before=pbi, pseudo=name)
            )


@rule("S02")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    for n in ctx.evidence() if ctx.round == 1 else list(ctx.nodes()):
        _fix_node(ctx, n, out)
    return out
