"""S16 모든 섹션에 같은 페이드업·바운스 → 섹션마다 반복되는 등장 효과를 끄고 첫 섹션만 남김 (8절).

검사기와 같은 기준(signals/s16)으로 가장 많이 반복된 등장 효과를 찾아, 첫 섹션 말고는 그 효과를 단 요소에서 끈다.
- 애니메이션·트랜지션을 끈다 (animation: none, transition: none)
- AOS 같은 스크롤 등장 라이브러리는 등장 전 상태(투명·아래로 밀림)로 멈춰 있으므로 opacity: 1, transform: none으로
  최종 상태를 보여 준다
- 사용자 동작에 반응하는 짧은 트랜지션(hover)은 검사기가 이미 빼므로 건드리지 않는다
"""

from __future__ import annotations

from collections import Counter

from worker.rules.base import Decl, RuleContext, RuleOutput, rule
from worker.signals.s16_repeated_motion import _marks, _sections


@rule("S16")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    sp = ctx.signal_params
    secs = _sections(ctx.check, sp["min_sections"])
    per_sec = [{n.id: m for n in [s, *ctx.check.descendants(s)] if (m := _marks(n, sp))} for s in secs]
    counts = Counter(m for marks in per_sec for ms in marks.values() for m in set(ms))
    if not counts:
        return out
    mark, _ = counts.most_common(1)[0]
    hit = [
        (s, marks) for s, marks in zip(secs, per_sec, strict=True) if any(mark in ms for ms in marks.values())
    ]
    if ctx.params["keep_first"]:
        hit = hit[1:]
    for _, marks in hit:
        for node_id, ms in marks.items():
            if mark not in ms:
                continue
            n = ctx.tree.nodes[node_id]
            s = n.styles
            out.decls += [
                Decl(n.selector, "animation", "none", before=s.get("animation-name", "")),
                Decl(n.selector, "transition", "none", before=s.get("transition-property", "")),
            ]
            if mark.startswith(("aos:", "class:")):
                out.decls += [
                    Decl(n.selector, "opacity", "1", before=s.get("opacity", "")),
                    Decl(n.selector, "transform", "none", before=s.get("transform", "")),
                ]
    return out
