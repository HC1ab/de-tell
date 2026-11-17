"""S07 제목의 한 단어만 이탤릭·색 강조 (P1 · 6점). 담당: #14

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): h1·h2 안 자식 span의 font-style·color·font-family가 부모와 다르고 글자 수가 부모의 40% 미만
강도: 해당 제목 비율

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S07")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#14)
