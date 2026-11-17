"""S12 같은 모서리·같은 그림자 카드 키트 (P1 · 6점). 담당: #11

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 카드형 요소의 80% 이상이 같은 border-radius와 같은 box-shadow
강도: 같은 값을 쓰는 비율

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S12")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#11)
