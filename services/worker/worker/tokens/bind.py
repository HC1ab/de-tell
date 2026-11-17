"""토큰 묶기 (PRD 8절 2단계). 담당: #25

원본 스타일 트리의 하드코딩된 색·모서리·그림자·글꼴 값을 군집화해 역할 토큰으로 묶는다.
각 Token.selectors에 그 값을 쓰는 요소를 기록해 두면 패치 생성이 이걸로 선택자를 만든다.
"""

from worker.collector.schema import StyleTree
from worker.contracts.selection import Locks
from worker.contracts.tokens import TokenSet


def bind_tokens(tree: StyleTree, locks: Locks | None = None) -> TokenSet:
    """원본 토큰. 잠근 색은 Token.locked=True."""
    raise NotImplementedError  # TODO(#25)
