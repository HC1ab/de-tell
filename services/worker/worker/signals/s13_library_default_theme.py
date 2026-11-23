"""S13 컴포넌트 라이브러리 기본 테마 그대로 (P1 · 4점). 담당: #11

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): shadcn/ui CSS 변수(--radius, --primary 등)가 기본값과 일치, 또는 Tailwind 기본 팔레트 값만 사용
강도: 일치 변수 비율

- shadcn: params.shadcn_defaults의 변수 중 기본값과 같은 것의 비율. 변수가 하나도 없으면 0
- Tailwind: 보이는 요소의 글자·배경·테두리 유채색이 tailwind_min_colors개 이상이고, 그중 팔레트 색 비율이 tailwind_ratio_min 이상이면 그 비율
- 둘 중 큰 값
"""

from functools import cache

from common.settings import get_settings
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, load_config, register
from worker.utils.color import delta_e, is_chromatic, to_hex
from worker.utils.css import px

_CHROMA_MIN = 0.03
_COLOR_PROPS = ("color", "background-color")


@cache
def _palette() -> tuple[frozenset[str], tuple[str, ...]]:
    pal = load_config(get_settings().config_dir / "tailwind_palette.yaml")
    hexes = [h.lower() for h in pal["v3"]] + [to_hex(c) for c in pal["v4"]]
    return frozenset(hexes), tuple(pal["v3"] + pal["v4"])


def _norm(v: str) -> str:
    return " ".join(str(v).split()).lower()


def _in_palette(hex_: str, max_de: float) -> bool:
    exact, all_colors = _palette()
    return hex_ in exact or any(delta_e(hex_, c) <= max_de for c in all_colors)


def _shadcn(ctx: CheckContext) -> tuple[float, list[str]]:
    defaults = ctx.params["shadcn_defaults"]
    root = ctx.tree.page.root_vars
    present = [v for v in defaults if v in root]
    if not present:
        return 0.0, []
    same = [v for v in present if _norm(root[v]) in {_norm(d) for d in defaults[v]}]
    return len(same) / len(defaults), same


def _tailwind(ctx: CheckContext) -> tuple[float, int]:
    p = ctx.params
    colors: set[str] = set()
    for n in ctx.nodes():
        s = n.styles
        vals = [s.get(k, "") for k in _COLOR_PROPS]
        vals += [
            s.get(f"border-{side}-color", "")
            for side in ("top", "right", "bottom", "left")
            if (px(s.get(f"border-{side}-width", "0px")) or 0) > 0
        ]
        colors.update(h for v in vals if v and is_chromatic(v, _CHROMA_MIN) and (h := to_hex(v)))
    if len(colors) < p["tailwind_min_colors"]:
        return 0.0, len(colors)
    ratio = sum(_in_palette(c, p["tailwind_delta_e_max"]) for c in colors) / len(colors)
    return (ratio if ratio >= p["tailwind_ratio_min"] else 0.0), len(colors)


@register("S13")
def check(ctx: CheckContext) -> SignalResult:
    sh, same = _shadcn(ctx)
    tw, n_colors = _tailwind(ctx)
    if sh == 0 and tw == 0:
        return SignalResult(strength=0)
    if sh >= tw:
        return SignalResult(
            strength=sh, selectors=["html"], note=f"shadcn/ui 기본값 그대로: {', '.join(same)}"
        )
    return SignalResult(
        strength=tw, selectors=["html"], note=f"유채색 {n_colors}개가 모두 Tailwind 기본 팔레트 값"
    )
