"""S01 보라·인디고 주색 (P0 · 10점). 담당: #16

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 주요 버튼·링크·강조 배경색의 OKLCH 색상각 270~310°, 채도 C ≥ 0.08
강도: 해당 색을 쓰는 상호작용 요소 비율

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S01")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#16)
