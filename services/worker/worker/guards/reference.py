"""참고 디자인 양방향 가드 (PRD 10.2절, FR-18). 담당: #44

원본 쪽은 보존 검증 결과를 재사용하고, 참고 쪽은 에셋 해시 일치 0개·스타일 벡터 2축 이상 다름·
(URL 참고만) 배치 유사도 증가 없음을 본다. 미달이면 details에 낮출 반영 강도를 넣는다.
"""

from worker.collector.schema import StyleTree
from worker.contracts.dna import StyleDna
from worker.contracts.guards import GuardResult
from worker.contracts.style import StyleVector


def check_reference(
    result_vector: StyleVector,
    dna: StyleDna,
    patched: dict[str, StyleTree],
    reference_tree: StyleTree | None = None,
) -> GuardResult:
    """reference_tree는 URL 참고일 때만 (배치 유사도 비교용)."""
    raise NotImplementedError  # TODO(#44)
