"""S11 카드 위·왼쪽 색 테두리 (P1 · 6점). 담당: #11

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): border-left 또는 border-top 너비 ≥ 2px, 유채색(C ≥ 0.05), 나머지 변은 테두리 없음 (::before 장식 포함 검토)
강도: 해당 카드 비율

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S11")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#11)
