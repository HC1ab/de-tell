"""S14 순서 없는 01·02·03 번호, 통계 배너 (P2 · 3점). 담당: #12

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): ol이 아닌 곳의 '01', '02', '03' 패턴, 또는 큰 숫자 + 라벨 3개 이상의 가로 행
강도: 0 또는 1

- 번호: 자기 텍스트가 '01'·'02.' 같은 요소가 ol 밖에 01·02·03 모두 있고, 글자가 step_font_min_px 이상일 때.
  10~16px짜리 작은 번호 라벨은 사람이 '큰 번호'로 보지 않았다 (#23 라벨 6곳 모두 0)
- 통계: 한 줄에 놓인 형제 stat_row_min개 이상이 모두 '큰 숫자(stat_font_min_px 이상) + 짧은 라벨'일 때.
  항목 글이 stat_item_max_chars보다 길면 설명이 붙은 카드라 통계 배너로 보지 않는다 (#23)
  숫자 뒤 단위는 한글 1~3자까지 받는다 ('0줄', '3개월')
- 글자 채움이 완전 투명한 번호는 보이지 않으므로 세지 않는다 (수정 규칙 #38이 번호를 이렇게 숨긴다.
  자리와 접근성 트리는 남는다). 글자 그라데이션(background-clip: text)은 투명 채움이라도 보이므로 센다
"""

import re

from worker.collector.schema import StyleNode
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.utils.color import is_visible
from worker.utils.css import has_gradient, px

_STEP = re.compile(r"^0([1-9])\.?$")
_STAT = re.compile(r"^[+~]?[\d][\d,.]*\s*(%|\+|x|K|M|B|[가-힣]{1,3})*\s*\+?$", re.I)


def _shown(n: StyleNode) -> bool:
    """글자가 화면에 그려지는가: 채움색(-webkit-text-fill-color, 없으면 color)이 투명이 아니거나 글자 그라데이션."""
    s = n.styles
    fill = s.get("-webkit-text-fill-color") or s.get("color", "")
    if not fill or is_visible(fill):
        return True
    clip = s.get("background-clip", "") + s.get("-webkit-background-clip", "")
    return "text" in clip and has_gradient(s.get("background-image", ""))


def _steps(ctx: CheckContext, min_font: float) -> list[StyleNode]:
    found: dict[int, StyleNode] = {}
    for n in ctx.nodes():
        m = _STEP.match(n.text.strip())
        big = (px(n.styles.get("font-size", "0px")) or 0) >= min_font
        if m and big and _shown(n) and not any(a.tag == "ol" for a in ctx.ancestors(n)):
            found.setdefault(int(m.group(1)), n)
    return [found[i] for i in (1, 2, 3)] if {1, 2, 3} <= found.keys() else []


def _is_stat(ctx: CheckContext, item: StyleNode, min_font: float, max_chars: int) -> bool:
    if len(ctx.text(item)) > max_chars:
        return False
    nodes = [item, *ctx.descendants(item)]
    num = next(
        (
            n
            for n in nodes
            if _STAT.match(n.text.strip()) and (px(n.styles.get("font-size", "0px")) or 0) >= min_font
        ),
        None,
    )
    return num is not None and any(n.text and n.id != num.id for n in nodes)


def _stat_row(ctx: CheckContext, p: dict) -> list[StyleNode]:
    for parent in ctx.nodes():
        for row in ctx.rows(parent):
            if len(row) >= p["stat_row_min"] and all(
                _is_stat(ctx, c, p["stat_font_min_px"], p["stat_item_max_chars"]) for c in row
            ):
                return row
    return []


@register("S14")
def check(ctx: CheckContext) -> SignalResult:
    if steps := _steps(ctx, ctx.params["step_font_min_px"]):
        return SignalResult(
            strength=1, selectors=[n.selector for n in steps], note="ol이 아닌 곳에 01·02·03 번호"
        )
    if row := _stat_row(ctx, ctx.params):
        return SignalResult(
            strength=1, selectors=[n.selector for n in row], note=f"큰 숫자 + 라벨 {len(row)}개짜리 통계 배너"
        )
    return SignalResult(strength=0)
