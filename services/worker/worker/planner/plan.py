"""LLM 토큰 계획 (PRD 8절 1단계, 9절). 담당: #26

LLM은 TokenPlan JSON만 낸다. 스키마·잠금·프리셋 범위를 벗어난 값은 버리고, 실패하면 최대 2회 재요청 후 그 안을 버린다.
프롬프트는 prompts/에 버전을 붙여 두고 TokenPlan.prompt_version에 기록한다.
"""

from worker.contracts.diagnosis import Diagnosis
from worker.contracts.dna import StyleDna
from worker.contracts.selection import Selection
from worker.contracts.tokens import TokenPlan, TokenSet


def plan_tokens(
    diagnosis: Diagnosis,
    selection: Selection,
    original: TokenSet,
    dna: StyleDna | None = None,
    retry_axes: list[str] | None = None,
) -> TokenPlan:
    """3안(보수적·균형·과감). retry_axes가 있으면 그 축만 다시 뽑는다 (다양성·클리셰 가드 재시도)."""
    raise NotImplementedError  # TODO(#26)
