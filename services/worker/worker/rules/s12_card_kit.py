"""S12 같은 모서리·같은 그림자 카드 키트 → 위계에 따라 모서리·그림자를 차등 (8절).

- 가장 큰 카드(위계상 가장 앞) 하나만 feature_radius_px로 둥글게 두고 그림자를 남긴다
- 나머지 카드는 card_radius_px로 줄이고, 그림자가 있으면 1px 중립 테두리선(box-shadow ring)으로 바꾼다.
  ring은 배치를 바꾸지 않는다
- 토큰 치환이 같은 값으로 모서리·그림자를 통일했어도 규칙이 덮는다 (토큰은 '모두 같게'라서 키트가 남는다)
"""

from __future__ import annotations

from worker.rules.base import Decl, RuleContext, RuleOutput, rule, with_alpha
from worker.signals.s12_card_kit import _shadow_key


@rule("S12")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    p = ctx.params
    kit = ctx.evidence()
    if not kit:
        return out
    feature = max(kit, key=lambda n: n.bbox.w * n.bbox.h)
    for n in kit:
        s = n.styles
        before = s.get("border-top-left-radius", "")
        r = p["feature_radius_px"] if n is feature else p["card_radius_px"]
        out.decls.append(Decl(n.selector, "border-radius", f"{r}px", before=before, override=True))
        if n is not feature and _shadow_key(s.get("box-shadow", "none")):
            ring = with_alpha(s.get("color", "#000000"), p["ring_alpha"])
            out.decls.append(
                Decl(
                    n.selector,
                    "box-shadow",
                    f"0 0 0 1px {ring}",
                    before=s.get("box-shadow", ""),
                    override=True,
                )
            )
    return out
