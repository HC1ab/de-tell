"""참고 디자인 스타일 DNA 추출: 스크린샷 1~3장 (PRD 10.2절, FR-10). 담당: #30

색은 픽셀 k-means, 글꼴 분류·모양 등급은 비전 LLM이 판정만 한다.
"""

from worker.contracts.dna import StyleDna


def extract_from_screenshots(images: list[bytes]) -> StyleDna:
    raise NotImplementedError  # TODO(#30)
