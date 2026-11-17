"""S02 그라데이션 남용 (배경·버튼·제목 글자) (P0 · 10점). 담당: #16

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): background-image에 gradient가 있는 히어로·버튼·섹션, 또는 background-clip: text
강도: 그라데이션 요소 수 / 히어로+버튼+섹션 수, 글자 그라데이션 있으면 최소 0.5

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S02")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#16)
