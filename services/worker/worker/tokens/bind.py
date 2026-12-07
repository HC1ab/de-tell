"""토큰 묶기 (PRD 8절 2단계). 담당: #25

원본 스타일 트리의 하드코딩된 색·모서리·그림자·글꼴 값을 군집화해 역할 토큰으로 묶는다.
각 Token.selectors에 그 값을 쓰는 요소를 기록해 두면 패치 생성이 이걸로 선택자를 만든다.

- 색: 면적 기준 대표색과 역할(worker.utils.palette, 참고 DNA와 같은 기준) → 주색·강조·배경·면·본문.
  면색이 배경과 합쳐졌으면 카드 배경색에서 따로 찾고, 보조 글자색·테두리색은 글자·테두리 표본에서 고른다
- 글꼴: 제목(h1~h3)과 본문에서 글자 수가 가장 많은 font-family
- 모양: 카드형 요소·면이 있는 버튼의 모서리 최빈값, 카드형 요소의 그림자 최빈값
- 어느 요소의 어느 속성이 어느 토큰인지는 bindings()가 정한다. 패치 생성(patch.py)도 같은 함수를 쓴다.
  값이 토큰과 같은(색은 CIEDE2000 기준 안) 요소만 묶고, 나머지는 패치에서 건드리지 않는다
- 잠금: 잠근 색과 같은 색 토큰은 locked=True. 잠근 요소와 그 하위 요소는 묶지 않는다
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from worker.collector.schema import StyleNode, StyleTree
from worker.contracts.selection import Locks
from worker.contracts.tokens import Token, TokenRole, TokenSet
from worker.utils.color import delta_e, parse, to_hex
from worker.utils.config import load_yaml
from worker.utils.css import is_card_like, is_interactive, px, radius
from worker.utils.palette import tree_palette

R = TokenRole
SIDES = ("top", "right", "bottom", "left")
HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
_TITLE_TAGS = ("h1", "h2", "h3")

DTCG_TYPES = {"color": "color", "font": "fontFamily", "radius": "dimension", "shadow": "shadow"}

# 속성 종류마다 묶을 수 있는 색 역할. 순서는 같은 거리일 때의 우선순위
_COLOR_CANDIDATES: dict[str, tuple[TokenRole, ...]] = {
    "bg": (R.BACKGROUND, R.SURFACE, R.PRIMARY, R.ACCENT),
    "text": (R.TEXT, R.TEXT_MUTED, R.PRIMARY, R.ACCENT),
    "border": (R.BORDER, R.PRIMARY, R.ACCENT, R.TEXT_MUTED),
}
_PALETTE_ROLES = {
    "background": R.BACKGROUND,
    "surface": R.SURFACE,
    "text": R.TEXT,
    "primary": R.PRIMARY,
    "accent": R.ACCENT,
}


@dataclass(frozen=True)
class Binding:
    """요소 하나의 속성 하나가 어느 토큰 값을 쓰는가."""

    selector: str
    property: str  # CSS 속성 (border-radius는 네 모서리를 한 번에)
    role: TokenRole
    value: str  # 원본 계산값


def _cfg() -> dict:
    return load_yaml("tokens.yaml")["bind"]


def locked_ids(tree: StyleTree, selectors: Iterable[str]) -> set[int]:
    """잠근 요소와 그 하위 요소의 노드 id."""
    roots = set(selectors)
    out: set[int] = set()
    for n in tree.nodes:  # 문서 순서라 부모가 먼저 나온다
        if n.selector in roots or (n.parent is not None and n.parent in out):
            out.add(n.id)
    return out


def _opaque(css: str) -> str | None:
    """불투명한 색이면 #rrggbb."""
    c = parse(css) if css else None
    if c is None or c.alpha() < _cfg()["min_alpha"]:
        return None
    return to_hex(css)


def _color_props(n: StyleNode) -> list[tuple[str, str, str]]:
    """(속성, 종류, #hex). 종류는 bg·text·border."""
    s = n.styles
    out = []
    if hx := _opaque(s.get("background-color", "")):
        out.append(("background-color", "bg", hx))
    if n.text and (hx := _opaque(s.get("color", ""))):
        out.append(("color", "text", hx))
    for side in SIDES:
        w = px(s.get(f"border-{side}-width", "0px")) or 0.0
        if w > 0 and s.get(f"border-{side}-style", "none") not in ("none", "hidden"):
            if hx := _opaque(s.get(f"border-{side}-color", "")):
                out.append((f"border-{side}-color", "border", hx))
    return out


def _uniform_radius(n: StyleNode) -> float | None:
    """네 모서리가 모두 같은 원형 모서리면 그 값(px)."""
    vals = [n.styles.get(f"border-{v}-{h}-radius", "") for v in ("top", "bottom") for h in ("left", "right")]
    if not all(vals) or len(set(vals)) != 1 or len(vals[0].split()) != 1:
        return None
    return radius(n)


def _shape_nodes(tree: StyleTree) -> tuple[list[StyleNode], list[StyleNode]]:
    """(카드형 요소, 면이 있는 버튼·링크). 참고 DNA 추출(#29)과 같은 기준."""
    visible = [n for n in tree.nodes if n.visible]
    kids = Counter(n.parent for n in visible if n.parent is not None)
    max_w = tree.page.viewport.width * load_yaml("style.yaml")["dna"]["card_width_max_ratio"]
    cards = [n for n in visible if n.bbox.w < max_w and is_card_like(n, kids[n.id])]
    card_ids = {n.id for n in cards}
    buttons = [n for n in visible if n.id not in card_ids and is_interactive(n) and is_card_like(n, 2)]
    return cards, buttons


def _text_weight(n: StyleNode) -> float:
    size = px(n.styles.get("font-size", "16px")) or 16.0
    return len(n.text) * size * size


def _mode(values: Iterable[str]) -> str | None:
    c = Counter(values)
    return c.most_common(1)[0][0] if c else None


def _extra_colors(tree: StyleTree, colors: dict[TokenRole, str]) -> None:
    """보조 글자색·테두리색. 이미 정한 역할 색과 같은 색은 건너뛴다."""
    cfg = _cfg()
    near = cfg["match_delta_e"]
    text: Counter[str] = Counter()
    border: Counter[str] = Counter()
    for n in tree.nodes:
        if not n.visible:
            continue
        for prop, kind, hx in _color_props(n):
            if kind == "text":
                text[hx] += _text_weight(n)
            elif kind == "border":
                side = prop.split("-")[1]
                length = n.bbox.w if side in ("top", "bottom") else n.bbox.h
                border[hx] += length * (px(n.styles.get(f"border-{side}-width", "0px")) or 0.0)

    def pick(samples: Counter[str], exclude: Iterable[TokenRole], min_share: float = 0.0) -> str | None:
        total = sum(samples.values()) or 1.0
        taken = [colors[r] for r in exclude if r in colors]
        for hx, w in samples.most_common():
            if w / total < min_share:
                return None
            if all(delta_e(hx, t) >= near for t in taken):
                return hx
        return None

    if R.TEXT_MUTED not in colors and (
        hx := pick(text, (R.TEXT, R.PRIMARY, R.ACCENT, R.BACKGROUND, R.SURFACE), cfg["text_muted_min_share"])
    ):
        colors[R.TEXT_MUTED] = hx
    if R.BORDER not in colors and (hx := pick(border, (R.PRIMARY, R.ACCENT))):
        colors[R.BORDER] = hx


def _surface(tree: StyleTree, colors: dict[TokenRole, str]) -> None:
    """면색: 대표색 군집에서 못 찾았으면 카드형 요소 배경색 중 가장 넓은 것.

    어두운 사이트는 카드 면색이 배경과 아주 가까워 대표색 군집에서 배경과 합쳐진다. 그래도 카드와 배경은
    따로 바뀌어야 하므로, 배경과 surface_min_delta_e 이상 다르면 면색 토큰으로 따로 둔다.
    """
    if R.SURFACE in colors:
        return
    cfg = _cfg()
    cards, _ = _shape_nodes(tree)
    area: Counter[str] = Counter()
    for n in cards:
        if hx := _opaque(n.styles.get("background-color", "")):
            area[hx] += n.bbox.w * n.bbox.h
    bg = colors.get(R.BACKGROUND)
    accents = [colors[r] for r in (R.PRIMARY, R.ACCENT) if r in colors]
    for hx, _ in area.most_common():
        if bg is not None and delta_e(hx, bg) < cfg["surface_min_delta_e"]:
            continue
        if any(delta_e(hx, a) < cfg["match_delta_e"] for a in accents):
            continue
        colors[R.SURFACE] = hx
        return


def _font_values(tree: StyleTree) -> dict[TokenRole, str]:
    heading: Counter[str] = Counter()
    body: Counter[str] = Counter()
    for n in tree.nodes:
        fam = n.styles.get("font-family")
        if not (n.visible and n.text and fam):
            continue
        (heading if n.tag in _TITLE_TAGS else body)[fam] += len(n.text)
    out = {}
    if heading:
        out[R.FONT_HEADING] = heading.most_common(1)[0][0]
    if body:
        out[R.FONT_BODY] = body.most_common(1)[0][0]
    return out


def _shape_values(tree: StyleTree) -> dict[TokenRole, str]:
    cards, buttons = _shape_nodes(tree)
    out = {}
    for role, nodes in ((R.RADIUS_CARD, cards), (R.RADIUS_BUTTON, buttons)):
        r = _mode(f"{v:g}px" for n in nodes if (v := _uniform_radius(n)) is not None)
        if r is not None:
            out[role] = r
    if shadow := _mode(n.styles.get("box-shadow", "none") for n in cards):
        out[R.SHADOW_CARD] = shadow
    return out


def _values(tree: StyleTree) -> dict[TokenRole, str]:
    colors: dict[TokenRole, str] = {}
    for e in tree_palette(tree):
        role = _PALETTE_ROLES.get(e.role)
        if role is not None and role not in colors:
            colors[role] = e.hex
    _surface(tree, colors)
    _extra_colors(tree, colors)
    return {**colors, **_font_values(tree), **_shape_values(tree)}


def bindings(tree: StyleTree, tokens: TokenSet, locks: Locks | None = None) -> list[Binding]:
    """요소마다 토큰 값을 쓰는 속성. 잠근 요소(하위 포함)는 뺀다.

    숨은 요소도 계산값이 있으면 묶는다 (모바일 메뉴처럼 데스크톱에서만 숨은 요소도 같은 색으로 바뀌게).
    """
    near = _cfg()["match_delta_e"]
    tol = _cfg()["radius_tolerance_px"]
    skip = locked_ids(tree, locks.selectors if locks else [])
    vals = {role: t.value for role, t in tokens.tokens.items()}
    color_hex = {role: to_hex(v) for role, v in vals.items() if role.value.startswith("color.") and to_hex(v)}
    cards, buttons = _shape_nodes(tree)
    shape_kind = {n.id: R.RADIUS_CARD for n in cards} | {n.id: R.RADIUS_BUTTON for n in buttons}

    out: list[Binding] = []
    for n in tree.nodes:
        if n.id in skip:
            continue
        for prop, kind, hx in _color_props(n):
            best = min(
                (
                    (delta_e(hx, color_hex[r]), i, r)
                    for i, r in enumerate(_COLOR_CANDIDATES[kind])
                    if r in color_hex
                ),
                default=None,
            )
            if best is not None and best[0] < near:
                out.append(Binding(n.selector, prop, best[2], n.styles[prop]))

        fam = n.styles.get("font-family")
        if n.text and fam:
            order = (R.FONT_HEADING, R.FONT_BODY) if n.tag in HEADINGS else (R.FONT_BODY, R.FONT_HEADING)
            role = next((r for r in order if vals.get(r) == fam), None)
            if role is not None:
                out.append(Binding(n.selector, "font-family", role, fam))

        if (role := shape_kind.get(n.id)) is not None and role in vals:
            r = _uniform_radius(n)
            target = px(vals[role])
            if r is not None and target is not None and abs(r - target) <= tol:
                out.append(Binding(n.selector, "border-radius", role, f"{r:g}px"))
        if shape_kind.get(n.id) == R.RADIUS_CARD and R.SHADOW_CARD in vals:
            shadow = n.styles.get("box-shadow", "none")
            if shadow == vals[R.SHADOW_CARD]:
                out.append(Binding(n.selector, "box-shadow", R.SHADOW_CARD, shadow))
    return out


def _is_locked_color(value: str, locked: list[str]) -> bool:
    hx = to_hex(value)
    near = _cfg()["match_delta_e"]
    return hx is not None and any((lh := to_hex(c)) and delta_e(hx, lh) < near for c in locked)


def bind_tokens(tree: StyleTree, locks: Locks | None = None) -> TokenSet:
    """원본 토큰. 잠근 색은 Token.locked=True."""
    locks = locks or Locks()
    values = _values(tree)
    tokens = {
        role: Token(
            role=role,
            type=DTCG_TYPES[role.value.split(".", 1)[0]],
            value=value,
            locked=role.value.startswith("color.") and _is_locked_color(value, locks.colors),
        )
        for role, value in values.items()
    }
    found = TokenSet(tokens=tokens)
    selectors: dict[TokenRole, list[str]] = {}
    for b in bindings(tree, found, locks):
        sels = selectors.setdefault(b.role, [])
        if not sels or sels[-1] != b.selector:
            sels.append(b.selector)
    for role, t in tokens.items():
        t.selectors = selectors.get(role, [])
    return found
