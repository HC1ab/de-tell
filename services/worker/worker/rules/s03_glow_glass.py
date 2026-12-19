"""S03 색 있는 글로우·글래스 카드 → 없애고 깊이가 의미 있는 카드 하나만 중립 그림자로 (8절).

- 글로우 카드: 가장 큰 카드 하나만 중립색 그림자(rules.yaml keep_shadow)로 바꾸고 나머지는 그림자를 지운다
- 글래스 카드: 배경 흐림을 끄고, 반투명 바탕을 그 뒤 바탕과 합성한 불투명 색으로 깐다 (보이는 색은 거의 같다)
"""

from __future__ import annotations

from worker.rules.base import Decl, RuleContext, RuleOutput, mix, rule, with_alpha
from worker.signals.s03_glow_glass import _has_glass, _has_glow
from worker.utils.color import flatten, parse


@rule("S03")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    p, sp = ctx.params, ctx.signal_params
    hits = ctx.evidence()
    glow = [
        n
        for n in hits
        if _has_glow(n.styles, sp["shadow_chroma_min"], sp["shadow_blur_min_px"], sp["shadow_lightness_min"])
    ]
    keep = max(glow, key=lambda n: n.bbox.w * n.bbox.h, default=None)
    for n in glow:
        before = n.styles.get("box-shadow", "")
        if n is keep:
            shade = with_alpha(mix("#111111", ctx.primary(), 0.08), p["shadow_alpha"])
            value = p["keep_shadow"].format(color=shade)
        else:
            value = "none"
        out.decls.append(Decl(n.selector, "box-shadow", value, before=before))
    for n in hits:
        if n in glow or not _has_glass(n.styles, sp["glass_bg_alpha_max"]):
            continue
        s = n.styles
        out.decls += [
            Decl(n.selector, "backdrop-filter", "none", before=s.get("backdrop-filter", "")),
            Decl(n.selector, "-webkit-backdrop-filter", "none", before=s.get("backdrop-filter", "")),
        ]
        bg = s.get("background-color", "")
        if parse(bg) is not None and n.parent is not None:
            behind = ctx.backdrop(ctx.tree.nodes[n.parent])
            solid = flatten(bg, behind).to_string(hex=True)
            out.decls.append(Decl(n.selector, "background-color", solid, before=bg))
    return out
