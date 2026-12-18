"""계산된 스타일 문자열 해석 유틸."""

from __future__ import annotations

import re
from typing import NamedTuple

from worker.collector.schema import StyleNode, StyleTree
from worker.utils.color import flatten, is_visible, parse

_PX = re.compile(r"^(-?\d+(?:\.\d+)?)px$")
_LENGTH = re.compile(r"-?\d+(?:\.\d+)?px")


def px(value: str) -> float | None:
    """'16px' → 16.0. px가 아니면 None (계산값은 대부분 px로 나온다)."""
    m = _PX.match(value.strip())
    return float(m.group(1)) if m else None


def split_top_level(value: str, sep: str = ",") -> list[str]:
    """괄호 안의 구분자는 무시하고 나눈다. 'rgba(0, 0, 0, .1) 0px 1px, ...' 같은 값용."""
    out, depth, cur = [], 0, []
    for ch in value:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == sep and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        out.append("".join(cur).strip())
    return out


def font_families(value: str) -> list[str]:
    """'"Noto Sans KR", Inter, sans-serif' → ['Noto Sans KR', 'Inter', 'sans-serif']"""
    return [f.strip().strip("\"'") for f in split_top_level(value) if f.strip()]


def first_font(value: str) -> str:
    fams = font_families(value)
    return fams[0] if fams else ""


class Shadow(NamedTuple):
    color: str
    x: float
    y: float
    blur: float
    spread: float
    inset: bool


_SHADOW_LEN = re.compile(r"^-?(?:\d+(?:\.\d+)?|\.\d+)(?:px)?$")
_SHADOW_COLOR = re.compile(r"(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\([^()]*\)|#[0-9a-fA-F]{3,8}\b")


def shadows(value: str) -> list[Shadow]:
    """box-shadow → 그림자 목록. 'none'이면 빈 목록.

    크롬 계산값 형식: 'rgba(99, 102, 241, 0.35) 0px 0px 24px 0px[, ...]' (색이 앞, inset은 뒤)
    토큰처럼 사람이 쓴 형식('0 8px 24px rgba(0,0,0,.2)', 단위 없는 0, 색이 뒤)도 읽는다.
    """
    if not value or value.strip() == "none":
        return []
    out = []
    for part in split_top_level(value):
        m = _SHADOW_COLOR.search(part)
        rest = (part[: m.start()] + " " + part[m.end() :]) if m else part
        words = rest.split()
        lengths = [float(w.removesuffix("px")) for w in words if _SHADOW_LEN.match(w)]
        named = [w for w in words if w != "inset" and not _SHADOW_LEN.match(w)]
        color = m.group(0) if m else (named[0] if named else "currentcolor")
        x, y, blur, spread = (lengths + [0.0] * 4)[:4]
        out.append(Shadow(color=color, x=x, y=y, blur=blur, spread=spread, inset="inset" in words))
    return out


def radius(node: StyleNode) -> float | None:
    """네 모서리가 같으면 그 값(px), 다르면 가장 큰 값. 정보가 없으면 None."""
    vals = [
        px(node.styles.get(k, "").split()[0]) if node.styles.get(k) else None
        for k in (
            "border-top-left-radius",
            "border-top-right-radius",
            "border-bottom-right-radius",
            "border-bottom-left-radius",
        )
    ]
    nums = [v for v in vals if v is not None]
    return max(nums) if nums else None


_GRADIENT = re.compile(r"\b(?:repeating-)?(?:linear|radial|conic)-gradient\(")
_COLOR_FN = re.compile(r"(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\([^()]*\)|#[0-9a-fA-F]{3,8}\b")
_BUTTON_INPUT_TYPES = frozenset({"button", "submit", "reset"})


def has_gradient(background_image: str) -> bool:
    """background-image 계산값에 CSS 그라데이션이 있는가 (url() 이미지는 제외)."""
    return bool(_GRADIENT.search(background_image or ""))


def gradient_colors(background_image: str) -> list[str]:
    """그라데이션 색 정지점의 색 문자열. 계산값은 'linear-gradient(90deg, rgb(..) 0%, rgb(..) 100%)' 꼴이다."""
    if not has_gradient(background_image):
        return []
    return _COLOR_FN.findall(background_image)


def is_interactive(node: StyleNode) -> bool:
    """버튼·링크 (a[href], button, role=button, input[type=button|submit|reset])."""
    if node.tag == "button" or node.attrs.get("role") == "button":
        return True
    if node.tag == "a":
        return "href" in node.attrs
    return node.tag == "input" and node.attrs.get("type", "").lower() in _BUTTON_INPUT_TYPES


def is_card_like(node: StyleNode, child_count: int) -> bool:
    """PRD 14.5절 '카드형 요소': 배경색이나 테두리·그림자가 있고 자식이 2개 이상인 블록."""
    s = node.styles
    has_bg = (
        is_visible(s.get("background-color", "transparent")) or s.get("background-image", "none") != "none"
    )
    has_border = any(
        (px(s.get(f"border-{side}-width", "0px")) or 0) > 0 for side in ("top", "right", "bottom", "left")
    )
    has_shadow = s.get("box-shadow", "none") != "none"
    return child_count >= 2 and (has_bg or has_border or has_shadow)


class InlineDecl(NamedTuple):
    value: str
    important: bool


def inline_declarations(style_attr: str) -> dict[str, InlineDecl]:
    """인라인 style 속성 → {속성 이름(소문자): 선언}. 같은 속성이 여러 번이면 마지막 것 (브라우저와 같음)."""
    out: dict[str, InlineDecl] = {}
    for decl in split_top_level(style_attr or "", ";"):
        name, sep, value = decl.partition(":")
        if not sep or not name.strip():
            continue
        value = value.strip()
        important = bool(re.search(r"!\s*important\s*$", value, re.IGNORECASE))
        if important:
            value = re.sub(r"\s*!\s*important\s*$", "", value, flags=re.IGNORECASE)
        name = name.strip()
        out[name if name.startswith("--") else name.lower()] = InlineDecl(value, important)
    return out


def _inline_sources(prop: str) -> tuple[str, ...]:
    """이 계산 속성에 값을 주는 인라인 선언 이름 (축약형 포함)."""
    if prop.startswith("background-"):  # background-color·image·clip 등은 'background' 줄임형으로도 정해진다
        return ("background", prop)
    if prop == "font-family":
        return ("font", "font-family")
    if prop == "border-radius":
        return ("border-radius",) + tuple(
            f"border-{v}-{h}-radius" for v in ("top", "bottom") for h in ("left", "right")
        )
    m = re.fullmatch(r"border-(top|right|bottom|left)-color", prop)
    if m:
        side = m.group(1)
        return ("border", "border-color", f"border-{side}", prop)
    return (prop,)


def inline_decl(node: StyleNode, prop: str) -> InlineDecl | None:
    """요소의 인라인 style이 이 속성 값을 정하면 그 선언 (축약형이면 축약형 선언). 없으면 None."""
    style = node.attrs.get("style")
    if not style:
        return None
    decls = inline_declarations(style)
    found = [decls[name] for name in _inline_sources(prop) if name in decls]
    if not found:
        return None
    return InlineDecl(found[-1].value, any(d.important for d in found))


def page_background(tree: StyleTree, node: StyleNode) -> str:
    """요소 뒤에 실제로 보이는 배경색 (불투명 #rrggbb). 불투명 배경을 만날 때까지 조상을 올라가 합성한다.

    배경 이미지·그라데이션은 보지 않는다. 아무 배경도 없으면 브라우저 기본 캔버스(흰색).
    """
    layers: list[str] = []
    cur: StyleNode | None = node
    while cur is not None:
        bg = cur.styles.get("background-color", "")
        c = parse(bg) if bg else None
        if c is not None and c.alpha() > 0:
            layers.append(bg)
            if c.alpha() >= 1:
                break
        cur = tree.nodes[cur.parent] if cur.parent is not None else None
    out = "white"
    for bg in reversed(layers):
        out = flatten(bg, out).to_string(hex=True)
    return out
