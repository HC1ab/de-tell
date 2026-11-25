"""글꼴 신호(S05~S08)가 같이 쓰는 도우미. 담당: #14

sNN_ 파일이 아니라 검사기로 등록되지 않는다. 글꼴 교체 규칙(#38)도 같은 판단을 쓸 수 있게 여기 둔다.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from worker.collector.schema import StyleNode
from worker.signals.base import CheckContext
from worker.utils.css import first_font, px

HEADING_TAGS = ("h1", "h2", "h3")
BODY_TAGS = ("p", "li", "dd", "blockquote", "td")


def headings(ctx: CheckContext, tags: Iterable[str] = HEADING_TAGS) -> list[StyleNode]:
    """잠기지 않은, 보이고 글자가 있는 제목."""
    tags = tuple(tags)
    return [n for n in ctx.nodes() if n.tag in tags and ctx.text(n).strip()]


def font_of(node: StyleNode) -> str:
    """첫 font-family (따옴표 없음)."""
    return first_font(node.styles.get("font-family", ""))


def body_font(ctx: CheckContext) -> tuple[str, list[StyleNode]]:
    """본문 글꼴: 본문 요소(p·li 등) 중 가장 많이 쓴 첫 글꼴. 본문 요소가 없으면 body. (글꼴, 그 글꼴을 쓴 요소)"""
    nodes = [n for n in ctx.nodes() if n.tag in BODY_TAGS and n.text.strip()]
    if not nodes:
        nodes = [n for n in ctx.nodes() if n.tag == "body"]
    if not nodes:
        return "", []
    font = Counter(font_of(n) for n in nodes).most_common(1)[0][0]
    return font, [n for n in nodes if font_of(n) == font]


def in_list(font: str, names: Iterable[str]) -> bool:
    """글꼴 이름이 목록에 있는가. 대소문자 무시, 'Geist Sans'·'Inter Variable'처럼 뒤에 붙은 변형 이름도 같은 글꼴로 본다."""
    f = font.strip().lower()
    for name in names:
        n = name.lower()
        if f == n or f.startswith(n + " "):
            return True
    return False


def font_size(node: StyleNode) -> float:
    return px(node.styles.get("font-size", "")) or 0.0


def letter_spacing_em(node: StyleNode) -> float:
    """letter-spacing을 글자 크기 대비 em으로. normal이면 0."""
    ls = px(node.styles.get("letter-spacing", "")) or 0.0
    size = font_size(node)
    return ls / size if size else 0.0
