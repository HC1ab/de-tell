"""S03 색 있는 글로우·글래스 카드 (P1 · 6점). 담당: #16

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): box-shadow 색의 C ≥ 0.05이고 blur ≥ 16px, 또는 backdrop-filter: blur
강도: 해당 카드 비율

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S03")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#16)
