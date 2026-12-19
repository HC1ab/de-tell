"""S04 영구 다크 모드 + 회색 본문 저대비 → 본문 대비를 올리고 순수 흰색 대신 색조 있는 중립색으로 (8절).

- 1회차: 진단 근거(대비가 모자란 본문)만. 글자색의 색상각을 살려 채도를 text_chroma로 맞추고, 대비가
  body_contrast_min을 넘을 때까지 밝기만 옮긴다 (어두운 바탕이면 밝게)
- 2회차부터: 어두운 바탕 위 본문 전체
- 바탕색은 바꾸지 않는다 (페이지 인상을 뒤집지 않으려고. 바탕 토큰은 토큰 계획이 정한다)
"""

from __future__ import annotations

from coloraide import Color

from worker.collector.schema import StyleNode
from worker.rules.base import Decl, RuleContext, RuleOutput, rule
from worker.signals.s04_dark_low_contrast import _body_text
from worker.utils.color import contrast, flatten, parse, to_oklch


def _oklch_hex(light: float, chroma: float, hue: float) -> str:
    return Color("oklch", [light, chroma, hue]).convert("srgb").fit(method="oklch-chroma").to_string(hex=True)


def legible(fg: str, bg: str, minimum: float, chroma: float) -> str | None:
    """fg의 색상각으로 bg 위 대비가 minimum 이상인 색. 이미 넘으면 None."""
    seen = flatten(fg, bg).to_string(hex=True)
    if contrast(seen, bg) >= minimum:
        return None
    o, b = to_oklch(seen), to_oklch(bg)
    hue = o.h if o and o.h is not None else (b.h if b and b.h is not None else 0.0)
    lighten = b is None or b.l < 0.5
    lo, hi = (o.l, 1.0) if lighten else (0.0, o.l)
    best = None
    for _ in range(24):  # 밝기 이분 탐색: 대비를 넘는 것 중 원래 밝기에 가장 가까운 값
        mid = (lo + hi) / 2
        cand = _oklch_hex(mid, chroma, hue)
        if contrast(cand, bg) >= minimum:
            best = cand
            hi, lo = (mid, lo) if lighten else (hi, mid)
        else:
            lo, hi = (mid, hi) if lighten else (lo, mid)
    end = 1.0 if lighten else 0.0
    return best or _oklch_hex(end, chroma, hue)


def _targets(ctx: RuleContext) -> list[StyleNode]:
    if ctx.round == 1:
        return ctx.evidence()
    dark = ctx.signal_params["bg_lightness_max"]
    return [n for n in _body_text(ctx.check) if (o := to_oklch(ctx.backdrop(n))) and o.l <= dark]


@rule("S04")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    p = ctx.params
    for n in _targets(ctx):
        fg = n.styles.get("color", "")
        if parse(fg) is None:
            continue
        new = legible(fg, ctx.backdrop(n), p["body_contrast_min"], p["text_chroma"])
        if new:
            out.decls.append(Decl(n.selector, "color", new, before=fg))
    return out
