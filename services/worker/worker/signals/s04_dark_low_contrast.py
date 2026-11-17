"""S04 영구 다크 모드 + 회색 본문 저대비 (P1 · 4점). 담당: #16

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): body 배경 L ≤ 0.2이고 본문 대비 < 7:1 (또는 회색 본문 C < 0.02)
강도: 0 또는 1

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S04")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#16)
