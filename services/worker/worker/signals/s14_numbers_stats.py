"""S14 순서 없는 01·02·03 번호, 통계 배너 (P2 · 3점). 담당: #12

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): ol이 아닌 곳의 '01', '02', '03' 패턴, 또는 큰 숫자 + 라벨 3개 이상의 가로 행
강도: 0 또는 1

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S14")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#12)
