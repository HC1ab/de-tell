"""CSS 패치 적용·재렌더 (#22).

원본 스냅샷에 패치 스타일시트만 주입해 두 뷰포트로 다시 렌더하고 스타일 트리·스크린샷을 돌려준다.
보존 검증·재진단 게이트·양방향 가드가 이 결과를 쓴다.
"""

from worker.collector.snapshot import Snapshot, ViewportCapture
from worker.contracts.tokens import CssPatch


def render_with_patch(snapshot: Snapshot, patch: CssPatch) -> dict[str, ViewportCapture]:
    raise NotImplementedError  # TODO(#22)
