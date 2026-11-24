"""후보 신호 C01~C08 (점수에 넣지 않음).

C01~C06: unslop(https://github.com/heydamir/unslop, CC BY 4.0, Damir Sokolovsky) 체크리스트 중 계산된 스타일로 판정할 수 있는 것.
C07~C08: 11/24 빌더별 조사(Gamma·Replit 추가 후 Gamma 사이트를 거의 못 잡던 문제)에서 찾은 것.
diagnose()의 점수·패턴 개수에는 들어가지 않고, eval/signal_eval.py가 AI·디자이너 출현율을 함께 잰다.
라벨로 효과가 확인되면 #47에서 정식 신호(배점 포함)로 올릴지 정한다. 설정은 config/signals.yaml의 candidates 절.

검사기 모양은 정식 신호와 같다: CheckContext → SignalResult.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from worker.collector.schema import StyleNode, StyleTree
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, load_config
from worker.utils.color import is_chromatic, is_visible, to_oklch
from worker.utils.css import font_families, px, radius

CANDIDATES: dict[str, Callable[[CheckContext], SignalResult]] = {}
_BLUR = re.compile(r"blur\((\d+(?:\.\d+)?)px\)")
_SPACING = [f"{k}-{s}" for k in ("margin", "padding") for s in ("top", "right", "bottom", "left")] + ["gap"]
_INTERACTIVE = {"a", "button"}


def candidate(cid: str):
    def deco(fn):
        CANDIDATES[cid] = fn
        return fn

    return deco


def run_candidates(
    tree: StyleTree, locked: list[str] | None = None, config: dict | None = None
) -> dict[str, SignalResult]:
    cfg = (config or load_config()).get("candidates", {})
    return {
        cid: CANDIDATES[cid](CheckContext(tree=tree, params=spec.get("params") or {}, locked=locked or []))
        for cid, spec in cfg.items()
        if cid in CANDIDATES
    }


def _has_surface(n: StyleNode) -> bool:
    s = n.styles
    return (
        is_visible(s.get("background-color", "transparent"))
        or (px(s.get("border-top-width", "0px")) or 0) > 0
    )


@candidate("C01")
def pill_everywhere(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    rounded = [
        n
        for n in ctx.nodes()
        if 0 < n.bbox.h <= p["control_max_h"] and (radius(n) or 0) > 0 and _has_surface(n)
    ]
    if len(rounded) < p["min_rounded"]:
        return SignalResult(strength=0)
    pills = [n for n in rounded if (radius(n) or 0) >= n.bbox.h / 2 - 1]
    return SignalResult(
        strength=len(pills) / len(rounded),
        selectors=[n.selector for n in pills],
        note=f"둥근 버튼·배지 {len(rounded)}개 중 {len(pills)}개가 완전 알약",
    )


@candidate("C02")
def many_accents(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    hues: list[tuple[float, str]] = []
    for n in ctx.nodes():
        if n.tag not in _INTERACTIVE and n.attrs.get("role") != "button":
            continue
        for prop in ("background-color", "color"):
            v = n.styles.get(prop, "")
            if v and is_chromatic(v, p["chroma_min"]) and (o := to_oklch(v)) and o.h is not None:
                hues.append((o.h, n.selector))
    groups: list[float] = []  # 색상각을 정렬해 hue_gap 이상 벌어질 때마다 새 강조색
    for h, _ in sorted(hues):
        if not groups or h - groups[-1] >= p["hue_gap"]:
            groups.append(h)
    if len(groups) > 1 and groups[0] + 360 - groups[-1] < p["hue_gap"]:  # 360° 감싸기 (빨강 양끝)
        groups.pop()
    extra = len(groups) - p["allowed"]
    if extra <= 0:
        return SignalResult(strength=0)
    return SignalResult(
        strength=min(1.0, extra / 2),
        selectors=list(dict.fromkeys(s for _, s in hues)),
        note=f"버튼·링크 강조색 {len(groups)}가지",
    )


@candidate("C03")
def heavy_weight(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    display = [
        n
        for n in ctx.nodes()
        if n.text and (px(n.styles.get("font-size", "0px")) or 0) >= p["display_min_px"]
    ]
    if not display:
        return SignalResult(strength=0)
    heavy = [n for n in display if int(float(n.styles.get("font-weight", "400") or 400)) >= p["weight_min"]]
    if not heavy:
        return SignalResult(strength=0)
    return SignalResult(
        strength=len(heavy) / len(display),
        selectors=[n.selector for n in heavy],
        note=f"큰 글자 {len(display)}개 중 {len(heavy)}개가 {p['weight_min']} 이상 굵기",
    )


@candidate("C04")
def decorative_motion(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    hits = []
    for n in ctx.nodes():
        classes = n.attrs.get("class", "").split()
        names = [x.strip() for x in n.styles.get("animation-name", "none").split(",")]
        if any(pat in c for c in classes for pat in p["class_patterns"]) or any(
            nm in p["animation_names"] for nm in names
        ):
            hits.append(n)
    if not hits:
        return SignalResult(strength=0)
    return SignalResult(
        strength=min(1.0, len(hits) / p["full_count"]),
        selectors=[n.selector for n in hits],
        note=f"장식용 반복·hover 모션 {len(hits)}곳",
    )


@candidate("C05")
def glow_blobs(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    hits = []
    for n in ctx.nodes():
        if n.text or min(n.bbox.w, n.bbox.h) < p["min_size_px"]:
            continue
        s = n.styles
        m = _BLUR.search(s.get("filter", ""))
        blurred = m is not None and float(m.group(1)) >= p["blur_min_px"]
        colored = is_chromatic(s.get("background-color", ""), 0.05) or "gradient" in s.get(
            "background-image", ""
        )
        radial = "radial-gradient" in s.get("background-image", "")
        if (blurred and colored) or (radial and not ctx.text(n)):
            hits.append(n)
    if not hits:
        return SignalResult(strength=0)
    return SignalResult(
        strength=min(1.0, len(hits) / p["full_count"]),
        selectors=[n.selector for n in hits],
        note=f"장식용 빛 번짐·블롭 {len(hits)}개",
    )


@candidate("C06")
def off_grid_spacing(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    total, off, sel = 0, 0, []
    for n in ctx.nodes():
        bad = False
        for prop in _SPACING:
            v = px(n.styles.get(prop, "0px").split()[0]) if n.styles.get(prop) else None
            if v is None or v <= p["hairline_max_px"]:
                continue
            total += 1
            if round(v, 1) % p["grid_px"]:
                off += 1
                bad = True
        if bad:
            sel.append(n.selector)
    if total == 0 or off == 0:
        return SignalResult(strength=0)
    return SignalResult(
        strength=off / total,
        selectors=sel[:50],
        note=f"간격 값 {total}개 중 {off}개가 {p['grid_px']}px 격자 밖",
    )


_HANGUL = re.compile(r"[가-힣]")


@candidate("C07")
def no_korean_webfont(ctx: CheckContext) -> SignalResult:
    """한글 문구의 글꼴 목록에 한글 글꼴이 하나도 없으면 OS 기본 글꼴(애플 SD 산돌고딕·맑은 고딕)로 보인다.

    Gamma 테마 글꼴(PP Mori, Crimson Pro 등)처럼 라틴 전용 글꼴만 지정한 사이트에서 흔하다.
    """
    p = ctx.params
    names = [k.lower() for k in p["korean_fonts"]]
    texts = [n for n in ctx.nodes() if n.text and _HANGUL.search(n.text)]
    if len(texts) < p["min_nodes"]:
        return SignalResult(strength=0)
    bare = [
        n
        for n in texts
        if not any(k in f.lower() for f in font_families(n.styles.get("font-family", "")) for k in names)
    ]
    if not bare:
        return SignalResult(strength=0)
    return SignalResult(
        strength=len(bare) / len(texts),
        selectors=[n.selector for n in bare[:50]],
        note=f"한글 문구 {len(texts)}개 중 {len(bare)}개가 한글 웹폰트 없이 기본 글꼴",
    )


@candidate("C08")
def slide_stack(ctx: CheckContext) -> SignalResult:
    """섹션마다 화면 가운데 같은 폭의 둥근 패널(배경색 있음)로 쌓인 슬라이드형 배치 (Gamma 카드 레이아웃)."""
    p = ctx.params
    vw = ctx.viewport.width
    seen: set[tuple[int, int]] = set()
    panels = []
    for n in ctx.nodes():
        if n.bbox.h < p["min_h"] or not (p["width_min"] * vw <= n.bbox.w <= p["width_max"] * vw):
            continue
        if abs(n.bbox.x + n.bbox.w / 2 - vw / 2) > p["center_tol"] * vw or (radius(n) or 0) < p["min_radius"]:
            continue
        if not is_visible(n.styles.get("background-color", "transparent")):
            continue
        key = (round(n.bbox.y), round(n.bbox.h))  # 같은 자리에 겹친 래퍼는 하나로
        if key not in seen:
            seen.add(key)
            panels.append(n)
    if len(panels) < p["min_panels"]:
        return SignalResult(strength=0)
    return SignalResult(
        strength=1,
        selectors=[n.selector for n in panels],
        note=f"가운데 둥근 섹션 패널 {len(panels)}개가 쌓임",
    )
