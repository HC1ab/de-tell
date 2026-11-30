"""S07 제목의 한 단어만 이탤릭·색 강조 (P1 · 6점). 담당: #14

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): h1·h2 안 자식 span의 font-style·color·font-family가 부모와 다르고 글자 수가 부모의 40% 미만
강도: 해당 제목 비율

- 자식 = 제목 안의 인라인 요소(span·em·i·strong·b·mark). 그라데이션 글자(background-clip: text)도 색이 다른 것으로 본다
- 굵기만 다른 강조(strong)는 해당하지 않는다 (수정 방향이 '굵기·크기 대비로 위계 표현'이라서)
- 글자 수는 공백을 뺀 수

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.collector.schema import StyleNode
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.signals.fonts import font_of, headings

_INLINE = ("span", "em", "i", "strong", "b", "mark")


def _len(s: str) -> int:
    return len("".join(s.split()))


def _gradient_text(n: StyleNode) -> bool:
    s = n.styles
    clip = s.get("background-clip", "") + s.get("-webkit-background-clip", "")
    return "text" in clip and "gradient" in s.get("background-image", "")


def _differs(child: StyleNode, parent: StyleNode) -> list[str]:
    out = []
    if child.styles.get("font-style") != parent.styles.get("font-style"):
        out.append("기울임")
    if child.styles.get("color") != parent.styles.get("color") or _gradient_text(child):
        out.append("색")
    if font_of(child) != font_of(parent):
        out.append("글꼴")
    return out


@register("S07")
def check(ctx: CheckContext) -> SignalResult:
    ratio_max = ctx.params["span_text_ratio_max"]
    hs = headings(ctx, ("h1", "h2"))
    hits: list[StyleNode] = []
    kinds: set[str] = set()
    for h in hs:
        total = _len(ctx.text(h))
        for c in ctx.descendants(h):
            if c.tag not in _INLINE:
                continue
            n = _len(ctx.text(c))
            diff = _differs(c, h)
            if n and diff and n < total * ratio_max:
                hits.append(h)
                kinds |= set(diff)
                break
    if not hs or not hits:
        return SignalResult(strength=0.0)
    note = f"제목 {len(hs)}개 중 {len(hits)}개가 한 단어만 {'·'.join(sorted(kinds))} 강조"
    return SignalResult(strength=len(hits) / len(hs), selectors=[h.selector for h in hits], note=note)
