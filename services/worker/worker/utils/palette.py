"""스타일 트리 → 대표색과 면적 비율, 역할 (PRD 10.2절 'URL일 때 색: 계산된 스타일에서 역할별 색').

참고 DNA 추출(#29)과 프리셋 추천의 원본 팔레트 온도(#17)가 같이 쓴다. 기준값은 config/style.yaml의 palette.

면적은 근사다.
- 배경: 요소 면적에서 자기 배경을 가진 자식 면적을 뺀 '보이는' 면적. 아무 배경도 없는 곳은 흰 캔버스
- 글자: 글자 수 × font-size² × text_area_ratio
- 테두리: 둘레 × 두께
"""

from __future__ import annotations

from dataclasses import dataclass, field

from worker.collector.schema import StyleNode, StyleTree
from worker.utils.color import delta_e, is_chromatic, parse, to_hex
from worker.utils.config import load_yaml
from worker.utils.css import is_interactive, px

_SIDES = ("top", "right", "bottom", "left")


@dataclass
class PaletteEntry:
    hex: str
    area: float  # 전체 측정 면적 대비 비율 0~1
    role: str = "other"  # background·surface·text·primary·accent·other
    kinds: set[str] = field(default_factory=set)  # bg·text·border·button


def _opaque_bg(node: StyleNode) -> str | None:
    bg = node.styles.get("background-color", "")
    c = parse(bg) if bg else None
    return bg if c is not None and c.alpha() > 0 else None


def _samples(tree: StyleTree, text_ratio: float) -> list[tuple[str, float, str]]:
    """(색, 면적, 종류) 목록. 종류는 bg·text·border·button."""
    out: list[tuple[str, float, str]] = []
    visible = [n for n in tree.nodes if n.visible]
    painted_child_area: dict[int, float] = {}
    for n in visible:
        if n.parent is not None and _opaque_bg(n):
            painted_child_area[n.parent] = painted_child_area.get(n.parent, 0.0) + n.bbox.w * n.bbox.h

    doc_area = tree.page.doc_width * tree.page.doc_height
    root_painted = False
    for n in visible:
        bg = _opaque_bg(n)
        if bg:
            area = max(0.0, n.bbox.w * n.bbox.h - painted_child_area.get(n.id, 0.0))
            if n.tag in ("html", "body"):
                area = max(area, doc_area - painted_child_area.get(n.id, 0.0))
                root_painted = True
            out.append((bg, area, "button" if is_interactive(n) else "bg"))
        if n.text:
            size = px(n.styles.get("font-size", "16px")) or 16.0
            out.append(
                (n.styles.get("color", "rgb(0, 0, 0)"), len(n.text) * size * size * text_ratio, "text")
            )
        for side in _SIDES:
            w = px(n.styles.get(f"border-{side}-width", "0px")) or 0.0
            if w > 0 and n.styles.get(f"border-{side}-style", "none") != "none":
                length = n.bbox.w if side in ("top", "bottom") else n.bbox.h
                out.append((n.styles.get(f"border-{side}-color", ""), length * w, "border"))
    if not root_painted:  # 투명한 html·body 뒤는 흰 캔버스
        covered = sum(a for _, a, k in out if k in ("bg", "button"))
        out.append(("rgb(255, 255, 255)", max(0.0, doc_area - covered), "bg"))
    return [(c, a, k) for c, a, k in out if a > 0 and parse(c) is not None and parse(c).alpha() > 0]


def tree_palette(tree: StyleTree) -> list[PaletteEntry]:
    """면적이 큰 순서의 대표색 (최대 max_colors개). 비슷한 색은 합친다."""
    cfg = load_yaml("style.yaml")["palette"]
    samples = _samples(tree, cfg["text_area_ratio"])
    total = sum(a for _, a, _ in samples) or 1.0

    clusters: list[PaletteEntry] = []
    for css, area, kind in sorted(samples, key=lambda s: -s[1]):
        hx = to_hex(css)
        if hx is None:
            continue
        for c in clusters:
            if delta_e(c.hex, hx) < cfg["merge_delta_e"]:
                c.area += area / total
                c.kinds.add(kind)
                break
        else:
            clusters.append(PaletteEntry(hex=hx, area=area / total, kinds={kind}))
    clusters.sort(key=lambda c: -c.area)
    _assign_roles(clusters, cfg["chromatic_min"])
    return clusters[: cfg["max_colors"]]


def _assign_roles(clusters: list[PaletteEntry], chroma_min: float) -> None:
    def take(pred, role: str) -> None:
        if any(c.role == role for c in clusters):
            return
        for c in clusters:
            if c.role == "other" and pred(c):
                c.role = role
                return

    def chromatic(c: PaletteEntry) -> bool:
        return is_chromatic(c.hex, chroma_min)

    take(lambda c: "bg" in c.kinds, "background")
    take(lambda c: "text" in c.kinds, "text")
    take(lambda c: "button" in c.kinds and chromatic(c), "primary")  # 버튼 배경색이 주색
    take(chromatic, "primary")
    take(chromatic, "accent")
    take(lambda c: "bg" in c.kinds or "button" in c.kinds, "surface")
