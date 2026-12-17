"""S09 가운데 히어로 + 제목 위 알약 배지 → 텍스트 정렬을 바꾸고 배지를 평범한 텍스트로 (7·8절).

배치(상자 위치·크기)는 바꾸지 않는다. 텍스트 정렬만 바꾸고, 배지는 바탕·테두리·그림자를 지운다.
- 1회차: h1과, h1과 같은 부모 안에서 가운데 정렬된 글자 요소(부제·버튼 묶음 등)를 왼쪽 정렬로
- 2회차부터: h1 위로 ancestor_levels 단계 조상까지 가운데 정렬을 푼다 (부모가 정렬을 물려주는 경우)
- 배지의 테두리는 border-style: none으로 지운다 (1~2px 줄어드는 정도라 보존 허용 오차 안)
- 제목 크기 대비는 글자 크기를 바꾸면 배치가 흔들려 '중' 강도에서는 하지 않는다
"""

from __future__ import annotations

from worker.collector.schema import StyleNode
from worker.rules.base import Decl, RuleContext, RuleOutput, rule
from worker.utils.color import is_visible

_CENTER = ("center", "-webkit-center")


def _align(n: StyleNode, value: str) -> Decl | None:
    v = n.styles.get("text-align", "")
    return Decl(n.selector, "text-align", value, before=v) if v in _CENTER else None


@rule("S09")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    ev = ctx.evidence()
    h1 = next((n for n in ev if n.tag == "h1"), None)
    if h1 is None:
        return out
    align = ctx.params["align"]
    targets = [h1]
    if h1.parent is not None:
        parent = ctx.tree.nodes[h1.parent]
        targets += [c for c in ctx.check.children(parent) if c.id != h1.id and ctx.check.text(c).strip()]
        if ctx.round > 1:
            node = parent
            for _ in range(ctx.params["ancestor_levels"]):
                targets.append(node)
                if node.parent is None:
                    break
                node = ctx.tree.nodes[node.parent]
    for n in targets:
        if not ctx.check.is_locked(n) and (d := _align(n, align)):
            out.decls.append(d)

    for badge in ev:
        if badge.id == h1.id:
            continue
        s = badge.styles
        if is_visible(s.get("background-color", "transparent")):
            out.decls.append(
                Decl(badge.selector, "background-color", "transparent", before=s["background-color"])
            )
        if s.get("background-image", "none") != "none":
            out.decls.append(Decl(badge.selector, "background-image", "none", before=s["background-image"]))
        if s.get("box-shadow", "none") != "none":
            out.decls.append(Decl(badge.selector, "box-shadow", "none", before=s["box-shadow"]))
        if any(
            s.get(f"border-{side}-style", "none") != "none" for side in ("top", "right", "bottom", "left")
        ):
            out.decls.append(
                Decl(badge.selector, "border-style", "none", before=s.get("border-top-style", ""))
            )
    return out
