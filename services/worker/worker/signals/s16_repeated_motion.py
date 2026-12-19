"""S16 모든 섹션에 같은 페이드업·바운스 (P2 · 3점). 담당: #12

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 3개 이상 섹션에 같은 등장 애니메이션(같은 keyframes, AOS·fade-up 클래스, 같은 transition)
강도: 해당 섹션 비율

- 섹션: <section>이 min_sections개 이상이면 그것, 아니면 main(없으면 body)에서 자식이 하나뿐인 래퍼를 내려간 뒤의 자식 블록
- 섹션마다 등장 효과 표식을 모은다: animation-name, data-aos 값, class_patterns에 걸리는 클래스,
  높이 block_min_px 이상 블록의 opacity·transform·all transition (transition_min_s 이상)
- 같은 표식을 가진 섹션이 min_sections개 이상이면 해당
- data-aos·클래스 표식은 움직임을 명시적으로 끈 요소(animation-name: none이고 transition-property: none)에서는
  세지 않는다. 수정 규칙(#38)이 효과를 끄면 속성·클래스는 남아도 더는 반복 모션이 아니다.
  브라우저 기본 transition-property는 all이라 CSS가 없는 표식은 그대로 센다
- JS로 인라인 스타일만 바꾸는 애니메이션(framer-motion 등)은 계산된 스타일에 흔적이 없어 잡지 못한다
"""

from collections import Counter

from worker.collector.schema import StyleNode
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register

_SECTION_MIN_H = 200


def _seconds(v: str) -> float:
    v = v.strip()
    try:
        return float(v[:-2]) / 1000 if v.endswith("ms") else float(v.rstrip("s"))
    except ValueError:
        return 0.0


def _sections(ctx: CheckContext, min_count: int) -> list[StyleNode]:
    secs = [n for n in ctx.nodes() if n.tag == "section"]
    if len(secs) >= min_count:
        return secs
    root = next((n for n in ctx.nodes() if n.tag == "main"), None) or next(
        (n for n in ctx.nodes() if n.tag == "body"), None
    )
    if root is None:
        return []
    while len(kids := ctx.children(root)) == 1:
        root = kids[0]
    return [k for k in kids if k.bbox.h >= _SECTION_MIN_H]


def _motion_off(s: dict[str, str]) -> bool:
    no_animation = all(x.strip() in ("", "none") for x in s.get("animation-name", "none").split(","))
    return no_animation and s.get("transition-property", "all").strip() == "none"


def _marks(n: StyleNode, p: dict) -> set[str]:
    s, out = n.styles, set()
    moves = not _motion_off(s)
    for name in s.get("animation-name", "none").split(","):
        if name.strip() not in ("", "none"):
            out.add(f"animation:{name.strip()}")
    if moves and (aos := n.attrs.get("data-aos")):
        out.add(f"aos:{aos}")
    for cls in n.attrs.get("class", "").split() if moves else []:
        if any(pat in cls.lower() for pat in p["class_patterns"]):
            out.add(f"class:{cls}")
    if n.bbox.h >= p["block_min_px"]:
        props = [x.strip() for x in s.get("transition-property", "").split(",")]
        durs = [_seconds(x) for x in s.get("transition-duration", "0s").split(",")]
        for i, prop in enumerate(props):  # duration 목록은 property 수만큼 반복된다 (CSS 규칙)
            dur = durs[i % len(durs)]
            if prop in ("opacity", "transform", "all") and dur >= p["transition_min_s"]:
                out.add(f"transition:{prop} {dur:g}s")
    return out


@register("S16")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    secs = _sections(ctx, p["min_sections"])
    if len(secs) < p["min_sections"]:
        return SignalResult(strength=0)
    per_sec = [set().union(*(_marks(n, p) for n in [s, *ctx.descendants(s)])) for s in secs]
    counts = Counter(m for marks in per_sec for m in marks)
    if not counts:
        return SignalResult(strength=0)
    mark, count = counts.most_common(1)[0]
    if count < p["min_sections"]:
        return SignalResult(strength=0)
    hit = [s for s, marks in zip(secs, per_sec, strict=True) if mark in marks]
    return SignalResult(
        strength=count / len(secs),
        selectors=[s.selector for s in hit],
        note=f"섹션 {len(secs)}개 중 {count}개에 같은 등장 효과 ({mark})",
    )
