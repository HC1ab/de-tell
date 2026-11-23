"""참고 디자인 스타일 DNA 추출: URL (PRD 10.2절, FR-10). 담당: #29

수집기(capture_url)로 참고 페이지를 스냅샷한 뒤 스타일 트리에서 색·글꼴·모양·여백 밀도만 뽑는다.
배치·로고·이미지·문구는 가져오지 않는다 (StyleDna에 필드가 없음).

- 색: 계산된 스타일의 면적 기준 대표색 5~6개와 역할 (worker.utils.palette)
- 글꼴: 제목(h1~h3) font-family 분류 + 같은 분류의 무료 글꼴 후보 (유료 글꼴 파일은 가져오지 않음)
- 모양: 카드형 요소·버튼의 모서리 중앙값 → 등급, 카드형 요소 중 그림자가 있는 비율과 그림자 크기 → 등급
- 여백 밀도: 섹션 세로 안쪽 여백의 중앙값 → 등급 (MVP는 표시만)
기준값은 config/style.yaml (palette, dna, radius, shadow, density).
"""

from __future__ import annotations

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
    free_font_candidates,
    radius_grade,
    shadow_grade,
)

_HEADINGS = ("h1", "h2", "h3")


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


def extract_from_tree(tree: StyleTree) -> StyleDna:
    cfg = load_yaml("style.yaml")["dna"]

    palette = [
        PaletteColor(hex=e.hex, role=e.role, area=round(min(e.area, 1.0), 4)) for e in tree_palette(tree)
    ]

    family = _heading_font(tree)
    fclass = font_class(family) if family else None
    candidates = (
        free_font_candidates(fclass, exclude=[first_font(family)], limit=cfg["font_candidates"])
        if fclass
        else []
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
