"""S08 대문자 라벨·제목 위 눈썹 라벨 (P1 · 4점). 담당: #14

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): text-transform: uppercase이고 font-size ≤ 14px, letter-spacing ≥ 0.05em인 요소가 3개 이상, 또는 제목 바로 위 짧은 라벨
강도: 해당 제목 비율

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S08")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#14)
