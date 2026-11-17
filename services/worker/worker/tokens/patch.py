"""CSS 패치 생성 (PRD 7절, 14.9절). 담당: #25

토큰 계획의 한 안을 원본 위에 덮어쓰는 스타일시트로 만든다.
- 원본 DOM은 건드리지 않는다. 선택자 우선순위로 덮고, 인라인 스타일은 !important 대신 속성값만 바꾼다
- 잠근 색·요소는 패치에서 뺀다
- 모든 변경은 Change(원인 포함)로 함께 돌려준다 (FR-14)
"""

from worker.collector.schema import StyleTree
from worker.contracts.selection import Locks
from worker.contracts.tokens import CssPatch, TokenSet, Variant


def build_patch(tree: StyleTree, original: TokenSet, variant: Variant, locks: Locks) -> CssPatch:
    raise NotImplementedError  # TODO(#25)
