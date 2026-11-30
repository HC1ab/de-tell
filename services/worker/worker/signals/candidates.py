"""후보 신호 C01~C15 (점수에 넣지 않음).

C01~C06: unslop(https://github.com/heydamir/unslop, CC BY 4.0, Damir Sokolovsky) 체크리스트 중 계산된 스타일로 판정할 수 있는 것.
C07~C08: 11/24 빌더별 조사(Gamma·Replit 추가 후 Gamma 사이트를 거의 못 잡던 문제)에서 찾은 것.
C09~C11: Humanizer(https://github.com/blader/humanizer, MIT) AI 글 패턴 중 웹 문구에서 셀 수 있는 것.
C12~C13: UI UX Pro Max(https://github.com/nextlevelbuilder/ui-ux-pro-max-skill, MIT)가 추천하는 랜딩 공식·효과.
  AI가 이 스킬로 만들면 남는 흔적이라, 반대로 'AI 같다' 쪽 근거로 본다.
C14~C15: Diagram Design(https://github.com/cathrynlavery/diagram-design, MIT)의 'AI slop' 반패턴 중 웹 페이지에도 해당하는 것.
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


def _in_tags(ctx: CheckContext, n: StyleNode, tags) -> bool:
    return n.tag in tags or any(a.tag in tags for a in ctx.ancestors(n))


_DASH = re.compile(r"[—–]| -- ")
_RANGE = re.compile(r"\d\s?[—–-]\s?\d")  # 2020–2024, 3–5만 원 같은 숫자 범위는 대시 남발이 아니다


@candidate("C09")
def dash_overuse(ctx: CheckContext) -> SignalResult:
    """Humanizer §8: 대시 하나는 사람도 쓰지만, 문구 전체에 대시가 잦으면 AI 글."""
    p = ctx.params
    texts = [n for n in ctx.nodes() if n.text and not _in_tags(ctx, n, ("code", "pre"))]
    chars = sum(len(n.text) for n in texts)
    hits = [n for n in texts if _DASH.search(_RANGE.sub("", n.text))]
    count = sum(len(_DASH.findall(_RANGE.sub("", n.text))) for n in hits)
    if chars < p["min_chars"] or count < p["min_dashes"]:
        return SignalResult(strength=0)
    rate = count / chars * 1000
    return SignalResult(
        strength=min(1.0, rate / p["full_per_1000"]),
        selectors=[n.selector for n in hits[:50]],
        note=f"문구 {chars}자에 대시 {count}개 (1000자당 {rate:.1f})",
    )


@candidate("C10")
def not_x_but_y(ctx: CheckContext) -> SignalResult:
    """Humanizer §1: 아무도 하지 않은 주장을 부정해 뒤쪽을 크게 보이게 하는 대비 문형."""
    p = ctx.params
    pats = [x.lower() for x in p["patterns"]]
    hits = [n for n in ctx.nodes() if n.text and any(x in n.text.lower() for x in pats)]
    if not hits:
        return SignalResult(strength=0)
    return SignalResult(
        strength=min(1.0, len(hits) / p["full_count"]),
        selectors=[n.selector for n in hits],
        note=f"'X가 아니라 Y' 대비 문형 {len(hits)}곳",
    )


_ARROW_ZONE = {"a", "button", "h1", "h2", "h3", "h4", "h5", "h6"}


@candidate("C11")
def arrow_decoration(ctx: CheckContext) -> SignalResult:
    """Humanizer §20: 제목·버튼에 장식으로 붙인 화살표 ("시작하기 →")."""
    p = ctx.params
    hits = [
        n
        for n in ctx.nodes()
        if n.text
        and any(a in n.text for a in p["arrows"])
        and _in_tags(ctx, n, _ARROW_ZONE)
        and not _in_tags(ctx, n, ("nav", "ol"))  # 브레드크럼 '홈 › 서비스'
    ]
    if not hits:
        return SignalResult(strength=0)
    return SignalResult(
        strength=min(1.0, len(hits) / p["full_count"]),
        selectors=[n.selector for n in hits],
        note=f"버튼·제목의 화살표 장식 {len(hits)}곳",
    )


def _filled(n: StyleNode) -> bool:
    s = n.styles
    return is_chromatic(s.get("background-color", ""), 0.05) or "gradient" in s.get("background-image", "")


@candidate("C12")
def closing_cta_band(ctx: CheckContext) -> SignalResult:
    """UI UX Pro Max 'Hero + Features + CTA' 공식의 끝: 푸터 바로 위, 색 배경 띠에 제목 + 버튼."""
    p = ctx.params
    vw = ctx.viewport.width
    nodes = list(ctx.nodes())
    doc_h = max((n.bbox.y + n.bbox.h for n in nodes), default=0)
    if not doc_h:
        return SignalResult(strength=0)
    for n in nodes:
        if not (n.bbox.w >= p["band_min_w"] * vw and p["band_min_h"] <= n.bbox.h <= p["band_max_h"]):
            continue
        if n.bbox.y < doc_h * (1 - p["tail_share"]) or _in_tags(ctx, n, ("footer",)):
            continue
        inside = list(ctx.descendants(n))
        if not any(d.tag in ("h1", "h2", "h3") for d in inside) or not any(
            d.tag in _INTERACTIVE for d in inside
        ):
            continue
        # 띠 자체나 띠 안의 큰 패널(폭 50% 이상)에 색·그라데이션 배경
        if _filled(n) or any(_filled(d) and d.bbox.w >= 0.5 * vw for d in inside):
            return SignalResult(strength=1, selectors=[n.selector], note="푸터 위 색 배경 CTA 띠")
    return SignalResult(strength=0)


@candidate("C13")
def hover_lift(ctx: CheckContext) -> SignalResult:
    """UI UX Pro Max 추천 효과 'feature card hover lift', 'CTA glow on hover'. 클래스 이름으로만 본다 (Tailwind)."""
    p = ctx.params
    hits = [
        n
        for n in ctx.nodes()
        if any(pat in c for c in n.attrs.get("class", "").split() for pat in p["class_patterns"])
    ]
    if not hits:
        return SignalResult(strength=0)
    return SignalResult(
        strength=min(1.0, len(hits) / p["full_count"]),
        selectors=[n.selector for n in hits],
        note=f"hover 들어올림·그림자 {len(hits)}곳",
    )


@candidate("C14")
def big_radius_cards(ctx: CheckContext) -> SignalResult:
    """Diagram Design: 상자 모서리는 6~10px까지. rounded-2xl(16px) 이상 카드가 대부분이면 AI 기본값."""
    p = ctx.params
    cards = [n for n in ctx.cards() if min(n.bbox.w, n.bbox.h) >= p["min_box_px"]]
    if len(cards) < p["min_cards"]:
        return SignalResult(strength=0)
    big = [n for n in cards if (radius(n) or 0) >= p["radius_min"]]
    if not big:
        return SignalResult(strength=0)
    return SignalResult(
        strength=len(big) / len(cards),
        selectors=[n.selector for n in big],
        note=f"카드 {len(cards)}개 중 {len(big)}개가 모서리 {p['radius_min']}px 이상",
    )


def _is_mono(family: str, names: list[str]) -> bool:
    """'JetBrains Mono'·'ui-monospace'처럼 mono로 끝나거나, 이름이 고정폭 글꼴 목록에 있을 때. 'Monotype Corsiva'는 아니다."""
    f = family.lower().strip()
    return f.endswith(("mono", "monospace")) or f in names


@candidate("C15")
def mono_everywhere(ctx: CheckContext) -> SignalResult:
    """Diagram Design: 고정폭 글꼴은 명령어·주소 같은 기술 문구에만. 라벨·본문에 두루 쓰면 '개발자 느낌' 흉내."""
    p = ctx.params
    texts = [n for n in ctx.nodes() if n.text and not _in_tags(ctx, n, p["code_tags"])]
    if not texts:
        return SignalResult(strength=0)
    mono = [
        n
        for n in texts
        if (fams := font_families(n.styles.get("font-family", ""))) and _is_mono(fams[0], p["mono_names"])
    ]
    if not mono:
        return SignalResult(strength=0)
    share = len(mono) / len(texts)
    return SignalResult(
        strength=min(1.0, share / p["full_share"]),
        selectors=[n.selector for n in mono[:50]],
        note=f"문구 {len(texts)}개 중 {len(mono)}개가 고정폭 글꼴",
    )
