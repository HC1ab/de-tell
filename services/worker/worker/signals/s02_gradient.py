"""S02 그라데이션 남용 (배경·버튼·제목 글자) (P0 · 10점). 담당: #16

판정: background-image에 gradient가 있는 히어로·버튼·섹션, 또는 background-clip: text
강도: 그라데이션 요소 수 / 히어로+버튼+섹션 수, 글자 그라데이션 있으면 최소 0.5

- 분모: 버튼·링크 + 섹션(섹션 태그, 또는 body·main 바로 아래의 화면 폭 띠) + 그라데이션 요소. 강도는 1을 넘지 않는다
- 무채색만 섞은 그라데이션(이미지 위 어둡게 깔기 등)은 세지 않는다. ::before·::after 장식 그라데이션은 센다
- 글자 그라데이션(background-clip: text)은 색과 상관없이 센다
"""

from worker.collector.schema import StyleNode
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.utils.color import is_chromatic
from worker.utils.css import gradient_colors, has_gradient, is_interactive

_SECTION_TAGS = frozenset({"section", "header", "footer", "main", "article", "aside"})
_BAND_PARENTS = frozenset({"body", "main"})


def _is_text_gradient(styles: dict[str, str]) -> bool:
    clip = {styles.get("background-clip", ""), styles.get("-webkit-background-clip", "")}
    return "text" in clip and has_gradient(styles.get("background-image", ""))


def _is_color_gradient(styles: dict[str, str], min_chroma: float) -> bool:
    return any(is_chromatic(c, min_chroma) for c in gradient_colors(styles.get("background-image", "")))


@register("S02")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    min_chroma = p["gradient_chroma_min"]
    band_w = ctx.tree.page.viewport.width * p["band_width_min"]

    def is_section(n: StyleNode) -> bool:
        if n.tag in _SECTION_TAGS:
            return True
        parent = ctx.tree.nodes[n.parent] if n.parent is not None else None
        return parent is not None and parent.tag in _BAND_PARENTS and n.bbox.w >= band_w

    base = 0  # 버튼·섹션 중 그라데이션이 없는 것
    text_hits: list[StyleNode] = []
    box_hits: list[StyleNode] = []
    for n in ctx.nodes():
        if _is_text_gradient(n.styles):
            text_hits.append(n)
        elif _is_color_gradient(n.styles, min_chroma) or any(
            _is_color_gradient(ps, min_chroma) for ps in n.pseudo.values()
        ):
            box_hits.append(n)
        elif is_interactive(n) or is_section(n):
            base += 1

    hits = text_hits + box_hits
    if not hits:
        return SignalResult(strength=0.0)
    strength = len(hits) / (base + len(hits))
    if text_hits:
        strength = max(strength, p["text_gradient_min_strength"])
    note = f"버튼·섹션·장식 {base + len(hits)}개 중 배경 그라데이션 {len(box_hits)}개, 글자 그라데이션 {len(text_hits)}개"
    return SignalResult(strength=strength, selectors=[n.selector for n in hits], note=note)
