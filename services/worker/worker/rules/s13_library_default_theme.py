"""S13 컴포넌트 라이브러리 기본 테마 그대로 → 기본 테마 변수를 새 토큰 값으로 덮음 (8절).

shadcn/ui 기본값 그대로인 :root 변수(--primary·--ring·--background·--foreground·--radius)를 바꾼다.
변수를 바꾸면 그 변수를 쓰는 모든 요소가 함께 바뀌어, 토큰 치환이 묶지 못한 요소까지 덮는다.
- 색 변수: 패치가 그 색을 이미 바꿨으면 그 값, 아니면 --primary·--ring만 새 주색으로 (배경·글자는 토큰 계획 몫)
- --radius: 패치가 모서리를 바꿨으면 그 값, 아니면 radius_fallback
- 값 형식은 원래 형식을 따른다 ('222.2 47.4% 11.2%' 같은 HSL 세 값, oklch(), 그 밖은 #hex)
- Tailwind 기본 팔레트만 쓰는 경우는 토큰 치환(#25)이 색을 바꾸는 것으로 푼다 (규칙에서 더 할 일 없음)
"""

from __future__ import annotations

import re
from collections import Counter

from coloraide import Color

from worker.rules.base import Decl, RuleContext, RuleOutput, rule
from worker.utils.color import parse

_HSL_TRIPLET = re.compile(r"^-?[\d.]+(?:deg)?\s+[\d.]+%\s+[\d.]+%$")


def _norm(v: str) -> str:
    return " ".join(str(v).split()).lower()


def _as_color(v: str) -> str | None:
    v = v.strip()
    if _HSL_TRIPLET.match(v):
        v = f"hsl({v})"
    return v if parse(v) is not None else None


def _format_like(original: str, color: str) -> str:
    c = Color(color)
    if _HSL_TRIPLET.match(original.strip()):
        h, s, lum = c.convert("hsl").coords(nans=False)
        return f"{h:.1f} {s * 100:.1f}% {lum * 100:.1f}%"
    if original.strip().lower().startswith("oklch"):
        light, chroma, hue = c.convert("oklch").coords(nans=False)
        return f"oklch({light:.3f} {chroma:.3f} {hue:.1f})"
    return c.convert("srgb").to_string(hex=True)


@rule("S13")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    p = ctx.params
    root = ctx.tree.page.root_vars
    defaults = ctx.signal_params["shadcn_defaults"]
    for var, role in p["vars"].items():
        value = root.get(var)
        if value is None or _norm(value) not in {_norm(d) for d in defaults.get(var, [])}:
            continue
        color = _as_color(value)
        if color is None:
            continue
        new = ctx.mapped(color) or (ctx.primary() if role == "primary" else None)
        if new:
            out.decls.append(Decl("html", var, _format_like(value, new), before=value))
    var = p["radius_var"]
    value = root.get(var)
    if value is not None and _norm(value) in {_norm(d) for d in defaults.get(var, [])}:
        radii = Counter(c.after for c in ctx.patch.changes if c.property == "border-radius")
        new = radii.most_common(1)[0][0] if radii else p["radius_fallback"]
        out.decls.append(Decl("html", var, new, before=value))
    return out
