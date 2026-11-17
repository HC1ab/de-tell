"""S15 이모지 아이콘, 한 가지 기본 아이콘 세트 (P2 · 3점). 담당: #12

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): nav·제목·카드 아이콘에 이모지 문자, 또는 svg의 class가 한 아이콘 세트(예: lucide)만
강도: 해당 아이콘 비율

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S15")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#12)
