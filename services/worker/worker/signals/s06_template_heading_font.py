"""S06 템플릿화된 제목 글꼴 (P1 · 4점). 담당: #14

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 제목 font-family가 Space Grotesk, Instrument Serif, Geist, Syne, Fraunces
강도: 0 또는 1

- 제목 = h1~h3의 첫 font-family. 하나라도 목록에 있으면 1
- 'Geist Sans'·'Fraunces Variable'처럼 변형 이름도 같은 글꼴로 본다

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.signals.fonts import font_of, headings, in_list


@register("S06")
def check(ctx: CheckContext) -> SignalResult:
    hits = [h for h in headings(ctx) if in_list(font_of(h), ctx.params["template_fonts"])]
    if not hits:
        return SignalResult(strength=0.0)
    fonts = sorted({font_of(h) for h in hits})
    return SignalResult(
        strength=1.0, selectors=[h.selector for h in hits], note=f"제목 글꼴 {', '.join(fonts)} (템플릿 글꼴)"
    )
