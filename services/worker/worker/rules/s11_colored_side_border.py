"""S11 카드 위·왼쪽 색 테두리 → 지우고 중립색 1px 구분선만 남김 (8절).

줄어든 테두리 두께만큼 같은 쪽 안쪽 여백을 늘려 내용 위치를 그대로 둔다 (보존 검증).
구분선 색은 그 카드의 글자색을 바탕에 divider_mix만큼 섞은 중립색이다.
"""

from __future__ import annotations

from worker.rules.base import Decl, RuleContext, RuleOutput, mix, rule
from worker.signals.s11_colored_side_border import _SIDES, _width
from worker.utils.color import is_chromatic
from worker.utils.css import px


@rule("S11")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    p, sp = ctx.params, ctx.signal_params
    for n in ctx.evidence():
        s = n.styles
        for side in ("left", "top"):
            w = _width(s, side)
            others = [_width(s, o) for o in _SIDES if o != side]
            color = s.get(f"border-{side}-color", "")
            if (
                w < sp["border_width_min_px"]
                or any(o > 1 for o in others)
                or not is_chromatic(color, sp["chroma_min"])
            ):
                continue
            keep = min(p["divider_px"], w)
            line = mix(ctx.backdrop(n), s.get("color", "#000000"), p["divider_mix"])
            pad = px(s.get(f"padding-{side}", "0px")) or 0
            out.decls += [
                Decl(
                    n.selector,
                    f"border-{side}-width",
                    f"{keep:g}px",
                    before=s.get(f"border-{side}-width", ""),
                ),
                Decl(n.selector, f"border-{side}-color", line, before=color),
                Decl(
                    n.selector,
                    f"padding-{side}",
                    f"{pad + w - keep:g}px",
                    before=s.get(f"padding-{side}", ""),
                ),
            ]
            break
    return out
