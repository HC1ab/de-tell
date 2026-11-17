"""참고 디자인 스타일 DNA 추출: URL (PRD 10.2절, FR-10). 담당: #29

수집기(capture_url)로 참고 페이지를 스냅샷한 뒤 스타일 트리에서 색·글꼴·모양·여백 밀도만 뽑는다.
배치·로고·이미지·문구는 가져오지 않는다 (StyleDna에 필드가 없음).
"""

from worker.collector.schema import StyleTree
from worker.contracts.dna import StyleDna


def extract_from_tree(tree: StyleTree) -> StyleDna:
    raise NotImplementedError  # TODO(#29)
