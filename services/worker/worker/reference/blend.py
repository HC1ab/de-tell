"""참고 반영 속성·강도 보간과 3안 구성 (PRD 10.2절, FR-26). 담당: #41

색은 OKLCH에서 원본 역할색 ↔ 참고 역할색 보간, 모서리·그림자는 수치 보간. 잠금이 항상 우선.
"""

from worker.contracts.dna import StyleDna
from worker.contracts.selection import Selection
from worker.contracts.tokens import TokenSet


def blend(original: TokenSet, dna: StyleDna, selection: Selection) -> list[dict]:
    """3안 각각에 고정할 토큰 값 (안 순서대로). planner가 이 값은 바꾸지 않고 나머지 축만 벌린다."""
    raise NotImplementedError  # TODO(#41)
