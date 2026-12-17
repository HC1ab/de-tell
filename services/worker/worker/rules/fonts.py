"""글꼴 규칙(S05·S06)이 같이 쓰는 도우미: 원본과 폭이 비슷한 무료 글꼴 고르기 (fonts.yaml pool).

원본 글꼴의 폭은 스타일 트리에서 잰다: 한 줄짜리 글자 요소의 (상자 너비 / 글자 수 / 글자 크기).
한글이 많으면 pool의 width(한글), 아니면 latin_width와 비교한다. 폭이 비슷할수록 보존 검증(IoU)을 통과하기 쉽다.

줄 높이: line-height가 normal이면 줄 높이가 글꼴마다 달라(같은 크기에서 15~20%) 글꼴만 바꿔도 상자가 커진다.
그래서 글꼴을 바꾸는 요소 중 line-height가 normal인 것은 원래 글꼴에서 잰 줄 높이 비율을 적어 높이를 지킨다.
"""

from __future__ import annotations

import re
from statistics import median

from worker.collector.schema import StyleNode
from worker.contracts.style import FontClass
from worker.signals.base import load_config as load_signal_config
from worker.signals.fonts import in_list
from worker.tokens.patch import font_imports
from worker.utils.config import load_yaml
from worker.utils.css import px

_HANGUL = re.compile(r"[가-힣]")
_GENERIC = {
    FontClass.SERIF: "serif",
    FontClass.SANS: "sans-serif",
    FontClass.DISPLAY: "sans-serif",
    FontClass.HANDWRITING: "cursive",
}


def avoided() -> list[str]:
    """새로 고르면 안 되는 글꼴: 기본 글꼴(S05)과 템플릿 제목 글꼴(S06)."""
    sig = load_signal_config()["signals"]
    p5, p6 = sig["S05"]["params"], sig["S06"]["params"]
    return [
        *p5["default_fonts"],
        *p5.get("default_stack_fonts", []),
        *(p5.get("korean_default_fonts") or []),
        *p6["template_fonts"],
    ]


def measure(nodes: list[StyleNode], text_of) -> tuple[float | None, bool]:
    """(글자 폭 / 글자 크기의 중앙값, 한글이 많은가). 잴 수 있는 요소가 없으면 폭은 None."""
    ratios, hangul, total = [], 0, 0
    for n in nodes:
        text = text_of(n).strip()
        size = px(n.styles.get("font-size", "")) or 0
        if len(text) < 4 or size <= 0 or n.bbox.h > size * 2:  # 두 줄 이상이면 상자 너비가 글자 폭이 아니다
            continue
        ratios.append(n.bbox.w / len(text) / size)
        hangul += len(_HANGUL.findall(text))
        total += len(text)
    return (median(ratios) if ratios else None), (total > 0 and hangul / total >= 0.3)


def _content_height(n: StyleNode) -> float:
    s = n.styles
    edges = ("padding-top", "padding-bottom", "border-top-width", "border-bottom-width")
    return n.bbox.h - sum(px(s.get(k, "0px")) or 0 for k in edges)


def line_height_ratio(nodes: list[StyleNode], text_of) -> float | None:
    """line-height: normal인 한 줄짜리 요소에서 잰 (줄 높이 / 글자 크기)의 중앙값."""
    ratios = []
    for n in nodes:
        size = px(n.styles.get("font-size", "")) or 0
        if size <= 0 or n.styles.get("line-height") != "normal" or not text_of(n).strip():
            continue
        r = _content_height(n) / size
        if 0.8 <= r <= 1.8:  # 두 줄 이상이면 빼고 한 줄짜리만
            ratios.append(r)
    return round(median(ratios), 3) if ratios else None


def pick(cls: FontClass, width: float | None, hangul: bool, exclude: list[str] = ()) -> str | None:
    """분류가 같은 무료 글꼴 중 폭이 가장 가까운 것. 그 분류에 없으면 None."""
    skip = [*avoided(), *exclude]
    pool = [f for f in load_yaml("fonts.yaml").get("pool") or [] if f["class"] == cls.value]
    pool = [f for f in pool if not in_list(f["family"], skip)]
    if not pool:
        return None
    key = "width" if hangul else "latin_width"
    if width is not None:
        pool.sort(key=lambda f: abs((f.get(key) or width) - width))
    return pool[0]["family"]


def font_value(family: str, cls: FontClass) -> str:
    return f'"{family}", {_GENERIC[cls]}'


def imports(values: list[str]) -> list[str]:
    return font_imports(values)
