"""참고 디자인 스타일 DNA 추출: URL (PRD 10.2절, FR-10). 담당: #29

수집기(capture_url)로 참고 페이지를 스냅샷한 뒤 스타일 트리에서 색·글꼴·모양·여백 밀도만 뽑는다.
배치·로고·이미지·문구는 가져오지 않는다 (StyleDna에 필드가 없음).

- 색: 계산된 스타일의 면적 기준 대표색 5~6개와 역할 (worker.utils.palette)
- 글꼴: 제목(h1~h3) font-family 분류 + 같은 분류의 무료 글꼴 후보 (유료 글꼴 파일은 가져오지 않음).
  참고 페이지가 무료 풀의 글꼴을 쓰면 그 글꼴이 1순위, 나머지는 한 줄짜리 인라인 글자 상자로 잰 한글 폭이 가까운 순
- 모양: 카드형 요소·버튼의 모서리 중앙값 → 등급, 카드형 요소 중 그림자가 있는 비율과 그림자 크기 → 등급
- 여백 밀도: 섹션 세로 안쪽 여백의 중앙값 → 등급 (MVP는 표시만)
기준값은 config/style.yaml (palette, dna, radius, shadow, density).
"""

from __future__ import annotations

import re
from statistics import median

from worker.collector.schema import StyleNode, StyleTree
from worker.contracts.dna import DnaSource, PaletteColor, StyleDna
from worker.contracts.style import ShadowGrade
from worker.guards.preserve import find_sections
from worker.utils.config import load_yaml
from worker.utils.css import first_font, is_card_like, is_interactive, px, radius
from worker.utils.palette import tree_palette
from worker.utils.style_axes import (
    density_grade,
    font_class,
    font_key,
    free_font_candidates,
    pool_family,
    radius_grade,
    shadow_grade,
)

_HEADINGS = ("h1", "h2", "h3")
_HANGUL = re.compile(r"[가-힣]")


def _shape_nodes(tree: StyleTree) -> tuple[list[StyleNode], list[StyleNode]]:
    """(카드형 요소, 버튼·링크 중 배경이나 테두리가 있는 것)."""
    visible = [n for n in tree.nodes if n.visible]
    kids: dict[int, int] = {}
    for n in visible:
        if n.parent is not None:
            kids[n.parent] = kids.get(n.parent, 0) + 1
    max_w = tree.page.viewport.width * load_yaml("style.yaml")["dna"]["card_width_max_ratio"]
    cards = [n for n in visible if n.bbox.w < max_w and is_card_like(n, kids.get(n.id, 0))]
    buttons = [n for n in visible if is_interactive(n) and is_card_like(n, 2)]  # 면이 있는 버튼만
    return cards, buttons


def _heading_font(tree: StyleTree) -> str:
    """제목 font-family. 제목이 없으면 본문 문단."""
    heads = [n for n in tree.nodes if n.tag in _HEADINGS and n.visible and n.styles.get("font-family")]
    body = [n for n in tree.nodes if n.tag == "p" and n.visible and n.styles.get("font-family")]
    src = heads or body
    return src[0].styles["font-family"] if src else ""


def _hangul_width(tree: StyleTree, family: str, cfg: dict) -> float | None:
    """제목 글꼴의 한글 글자 폭 / font-size (fonts.yaml width와 같은 단위). 제목 글꼴 표본이 없으면 페이지의 한글 글꼴.

    블록 요소의 상자는 줄 폭이라 못 쓰고, 자식 없는 display:inline 한 줄 상자만 잰다 (자간·좌우 안쪽 여백은 뺀다).
    """
    target = font_key(first_font(family))
    same, other = [], []
    for n in tree.nodes:
        s = n.styles
        if not (n.visible and n.text and s.get("display") == "inline") or tree.children(n.id):
            continue
        hangul = len(_HANGUL.findall(n.text))
        if hangul < 2 or hangul < cfg["font_width_hangul_ratio"] * len(n.text.replace(" ", "")):
            continue
        size = px(s.get("font-size", ""))
        if not size or n.bbox.h > 2 * size:  # 여러 줄이면 상자 폭이 글자 폭이 아님
            continue
        pad = sum(px(s.get(k, "0px")) or 0.0 for k in ("padding-left", "padding-right"))
        spacing = (px(s.get("letter-spacing", "0px")) or 0.0) * len(n.text)
        width = (n.bbox.w - pad - spacing) / (size * len(n.text))
        (same if font_key(first_font(s.get("font-family", ""))) == target else other).append(width)
    picked = same if len(same) >= cfg["font_width_min_samples"] else other
    return round(median(picked), 3) if len(picked) >= cfg["font_width_min_samples"] else None


def extract_from_tree(tree: StyleTree) -> StyleDna:
    cfg = load_yaml("style.yaml")["dna"]

    palette = [
        PaletteColor(hex=e.hex, role=e.role, area=round(min(e.area, 1.0), 4)) for e in tree_palette(tree)
    ]

    family = _heading_font(tree)
    fclass = font_class(family) if family else None
    candidates: list[str] = []
    if fclass:
        own = pool_family(family)  # 참고 페이지가 쓰는 무료 글꼴이면 그대로 쓰는 게 가장 가깝다
        candidates = ([own] if own else []) + free_font_candidates(
            fclass,
            exclude=[own] if own else [],
            near_width=_hangul_width(tree, family, cfg),
            limit=cfg["font_candidates"] - (1 if own else 0),
        )

    cards, buttons = _shape_nodes(tree)
    radii = [r for n in cards + buttons if (r := radius(n)) is not None]
    rgrade = radius_grade(median(radii)) if radii else None

    # 그림자: 카드형 요소 기준. 카드가 없으면 버튼, 그것도 없으면 보이는 모든 요소
    shaped = cards or buttons or [n for n in tree.nodes if n.visible]
    grades = [shadow_grade(n.styles.get("box-shadow", "none")) for n in shaped]
    with_shadow = [g for g in grades if g != ShadowGrade.NONE]
    if not with_shadow or (shaped is cards and len(with_shadow) / len(cards) < cfg["shadow_share_min"]):
        sgrade = ShadowGrade.NONE
    else:
        sgrade = ShadowGrade(round(median(int(g) for g in with_shadow)))

    pads = []
    for s in find_sections(tree):
        top, bottom = px(s.styles.get("padding-top", "0px")), px(s.styles.get("padding-bottom", "0px"))
        if top is not None and bottom is not None:
            pads.append((top + bottom) / 2)
    density = density_grade(median(pads)) if pads else None

    return StyleDna(
        source=DnaSource.URL,
        palette=palette,
        font_class=fclass,
        font_candidates=candidates,
        radius=rgrade,
        shadow=sgrade,
        density=density,
    )
