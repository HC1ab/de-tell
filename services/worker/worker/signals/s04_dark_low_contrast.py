"""S04 영구 다크 모드 + 회색 본문 저대비 (P1 · 4점). 담당: #16

판정: body 배경 L ≤ 0.2이고 본문 대비 < 7:1
강도: 0 또는 1

- 배경은 body만 보지 않고 본문 요소마다 실제로 깔린 배경색을 조상에서 찾아 합성한다 (body는 투명이고
  감싸는 div에 어두운 배경을 주는 경우가 흔하다). 배경 이미지·그라데이션은 보지 않는다
- 본문 글자 수 기준으로 text_share_min 이상이 어두운 배경 위에 있으면 다크 페이지
- 그중 text_share_min 이상이 대비 < body_contrast_max이면 1
- 14.5절의 '또는 회색 본문(C < 0.02)'은 뺐다. 검정 위 #999(7.4:1)처럼 또렷한 회색까지 저대비로 세서
  디자이너 다크 사이트 5곳이 모두 오탐이었다 (#23)
- 글자색이 완전 투명한 요소(그라데이션 글자·애니메이션 전 상태)는 보이지 않으므로 본문에서 뺀다
- 본문이 min_text_chars자보다 적으면 판정하지 않는다 (한 글자짜리 페이지가 100%로 잡혔다)
"""

from worker.collector.schema import StyleNode, StyleTree
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.utils.color import contrast, flatten, parse, to_oklch

_BODY_TAGS = frozenset({"p", "li", "dd", "td", "blockquote", "figcaption"})
_NOT_BODY_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6", "a", "button", "label", "nav", "code", "pre"})


def _page_background(tree: StyleTree, node: StyleNode) -> str:
    """요소 뒤에 실제로 보이는 배경색 (불투명 #rrggbb). 불투명 배경을 만날 때까지 조상을 올라가 합성한다."""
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
    out = "white"  # 아무 배경도 없으면 브라우저 기본 캔버스
    for bg in reversed(layers):
        out = flatten(bg, out).to_string(hex=True)
    return out


def _visible_text(n: StyleNode) -> bool:
    c = parse(n.styles.get("color", ""))
    return bool(n.text) and (c is None or c.alpha() > 0)


def _body_text(ctx: CheckContext) -> list[StyleNode]:
    nodes = [n for n in ctx.nodes() if _visible_text(n) and n.tag in _BODY_TAGS]
    if nodes:
        return nodes
    return [n for n in ctx.nodes() if _visible_text(n) and n.tag not in _NOT_BODY_TAGS]


@register("S04")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    texts = _body_text(ctx)
    total = sum(len(n.text) for n in texts)
    if total < p["min_text_chars"]:
        return SignalResult(strength=0.0)

    dark: list[tuple[StyleNode, str]] = []
    for n in texts:
        bg = _page_background(ctx.tree, n)
        if to_oklch(bg).l <= p["bg_lightness_max"]:
            dark.append((n, bg))
    dark_len = sum(len(n.text) for n, _ in dark)
    if dark_len / total < p["text_share_min"]:
        return SignalResult(strength=0.0)

    weak: list[StyleNode] = []
    for n, bg in dark:
        fg = n.styles.get("color", "")
        if parse(fg) is None:
            continue
        seen = flatten(fg, bg).to_string(hex=True)  # 반투명 글자는 배경과 합성
        if contrast(seen, bg) < p["body_contrast_max"]:
            weak.append(n)
    weak_len = sum(len(n.text) for n in weak)
    if weak_len / dark_len < p["text_share_min"]:
        return SignalResult(strength=0.0)

    ratio = round(weak_len / dark_len * 100)
    note = f"어두운 배경 위 본문 글자의 {ratio}%가 대비 {p['body_contrast_max']}:1 미만"
    return SignalResult(strength=1.0, selectors=[n.selector for n in weak], note=note)
