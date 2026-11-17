"""구조 보존 검증 (PRD 7절, FR-16). 담당: #28

- 텍스트·이미지·링크 100% 동일, DOM 트리와 섹션 순서 동일
- 섹션별 IoU ≥ 0.85 (데스크톱·모바일, 섹션 시작점을 맞춘 뒤 섹션 안에서)
- 페이지 높이 변화 ±15% 이내
실패한 안은 화면에 보여 주지 않는다.
"""

from worker.collector.schema import StyleTree
from worker.contracts.guards import GuardResult


def check_preservation(original: dict[str, StyleTree], patched: dict[str, StyleTree]) -> GuardResult:
    """키는 뷰포트 이름 ('desktop', 'mobile')."""
    raise NotImplementedError  # TODO(#28)
