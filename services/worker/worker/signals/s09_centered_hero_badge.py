"""S09 가운데 히어로 + 제목 위 알약 배지 (P0 · 8점). 담당: #11

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 첫 화면 h1이 text-align: center이고, h1 직전 형제가 30자 이하 텍스트에 border-radius ≥ 높이/2
강도: 0 또는 1 (배지 없으면 0.5)

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S09")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#11)
