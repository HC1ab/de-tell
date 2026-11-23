"""LLM 토큰 계획 (PRD 8절 1단계, 9절). 담당: #26

LLM은 TokenPlan JSON만 낸다. 스키마·잠금·프리셋 범위를 벗어난 값은 버리고, 실패하면 최대 2회 재요청 후 그 안을 버린다.
프롬프트는 prompts/에 버전을 붙여 두고 TokenPlan.prompt_version에 기록한다.
"""

from worker.contracts.diagnosis import Diagnosis
from worker.contracts.dna import StyleDna
from worker.contracts.selection import Selection
from worker.contracts.tokens import TokenPlan, TokenRole, TokenSet


def plan_tokens(
    diagnosis: Diagnosis,
    selection: Selection,
    original: TokenSet,
    dna: StyleDna | None = None,
    retry_axes: list[str] | None = None,
    *,
    fixed: list[dict[TokenRole, str]] | None = None,
    previous: TokenPlan | None = None,
    retry_variants: list[int] | None = None,
) -> TokenPlan:
    """3안(보수적·균형·과감)을 순서대로 돌려준다. 계약은 worker.pipeline 머리말 (#92).

    fixed: 안별 참고 반영 고정 토큰 (reference.blend.blend_variants). 이 값은 바꾸지 않고 나머지 축만 벌린다
    previous·retry_variants: 다시 뽑기. retry_variants(0부터) 안만 새로 뽑고 나머지는 previous 그대로 둔다.
        새 안은 남은 안과 retry_axes 축에서 달라야 한다
    LLM은 공용 클라이언트(worker.llm.get_client)로 부른다.
    """
    raise NotImplementedError  # TODO(#26)
