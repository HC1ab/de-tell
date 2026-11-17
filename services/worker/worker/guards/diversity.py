"""스타일 벡터와 3안 다양성 (PRD 11절, 14.7절, FR-13). 담당: #42"""

from worker.contracts.guards import GuardResult
from worker.contracts.style import StyleVector
from worker.contracts.tokens import TokenSet


def style_vector(tokens: TokenSet) -> StyleVector:
    raise NotImplementedError  # TODO(#42)


def distance(a: StyleVector, b: StyleVector) -> float:
    """색상각 차/180 + 등급 불일치 1의 가중 합. 기준값 0.5는 파일럿으로 확정 (15절)."""
    raise NotImplementedError  # TODO(#42)


def check_diversity(vectors: list[StyleVector], color_fixed: bool) -> GuardResult:
    """기본 규칙 또는 색 고정 시 규칙. 미달이면 retry_axes에 다시 뽑을 축."""
    raise NotImplementedError  # TODO(#42)
