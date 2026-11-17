"""S13 컴포넌트 라이브러리 기본 테마 그대로 (P1 · 4점). 담당: #11

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): shadcn/ui CSS 변수(--radius, --primary 등)가 기본값과 일치, 또는 Tailwind 기본 팔레트 값만 사용 (page.root_vars 참고)
강도: 일치 변수 비율

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register


@register("S13")
def check(ctx: CheckContext) -> SignalResult:
    raise NotImplementedError  # TODO(#11)
