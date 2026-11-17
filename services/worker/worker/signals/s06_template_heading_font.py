"""S06 템플릿화된 제목 글꼴 (P1 · 4점). 담당: #14

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 제목 font-family가 Space Grotesk, Instrument Serif, Geist, Syne, Fraunces
강도: 0 또는 1

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S06")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#14)
