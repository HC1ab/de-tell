"""신호별 수정 규칙 (PRD 8절 '신호별 수정 규칙' 표). 담당: #38

토큰 치환으로 해결되지 않는 신호를 규칙으로 처리해 패치에 덧붙인다.
배치 신호(S09·S10)는 배치를 바꾸지 않고 정렬·대비·강조 처리로만 푼다.
재진단 게이트(#37)가 남은 신호의 규칙만 다시 적용할 수 있게 `only`를 받는다.
"""

from worker.collector.schema import StyleTree
from worker.contracts.diagnosis import Diagnosis
from worker.contracts.selection import Selection
from worker.contracts.tokens import CssPatch


def apply_rules(
    tree: StyleTree,
    diagnosis: Diagnosis,
    patch: CssPatch,
    selection: Selection,
    only: set[str] | None = None,
) -> CssPatch:
    """patch에 규칙을 더한 새 패치. only가 있으면 그 신호 ID들의 규칙만."""
    raise NotImplementedError  # TODO(#38)
