"""재진단 게이트 (PRD 8절 5단계, FR-17). 담당: #37

수정본에 같은 신호 검사기를 다시 돌려, '없앨 수 있음' 묶음의 P0(S01, S02, S05, S09)가 남으면
retry_signals에 담아 돌려준다. 파이프라인이 그 신호 규칙만 다시 적용한다 (최대 3회).
S10은 완화 규칙 적용 여부만 본다. 잠근 요소의 신호는 대상이 아니다.
"""

from worker.collector.schema import StyleTree
from worker.contracts.guards import GuardResult
from worker.contracts.selection import Selection


def regate(patched: dict[str, StyleTree], selection: Selection) -> GuardResult:
    raise NotImplementedError  # TODO(#37)
