"""S05 기본 글꼴만 사용 (P0 · 10점). 담당: #14

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): h1~h3와 본문의 첫 font-family가 기본 글꼴 목록에 있음. 한글 목록은 #23 결과로 결정
강도: 제목 1·본문 1 중 해당 비율

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S05")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#14)
