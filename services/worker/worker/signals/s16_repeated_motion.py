"""S16 모든 섹션에 같은 페이드업·바운스 (P2 · 3점). 담당: #12

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 3개 이상 섹션에 같은 등장 애니메이션 (같은 keyframes, AOS·fade-up 클래스, 같은 transition). attrs의 data-aos*, styles의 animation-name·transition-* 참고
강도: 해당 섹션 비율

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S16")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#12)
