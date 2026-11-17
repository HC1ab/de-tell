"""새 클리셰 검사 (PRD 8절 4단계, FR-19). 담당: #43

config/cliches.yaml 군집에 해당하면 그 축만 다시 생성(retry_axes). 사용자가 직접 고른 값은 예외.
"""

from worker.contracts.guards import GuardResult
from worker.contracts.selection import Selection
from worker.contracts.tokens import TokenSet


def check_cliche(tokens: TokenSet, selection: Selection) -> GuardResult:
    raise NotImplementedError  # TODO(#43)
