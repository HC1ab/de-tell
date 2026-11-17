"""S10 아이콘 얹은 같은 카드 3~4열 (P0 · 8점). 담당: #11

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): 너비가 ±5% 같은 형제 3~4개, 각각 위쪽에 svg·img 아이콘 + 제목 + 문단
강도: 해당 그룹 수 / 카드형 그룹 수

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S10")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#11)
