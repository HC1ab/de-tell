"""스크린샷의 글꼴 분류·모양 등급을 비전 LLM에 묻는 부분 (PRD 9·10.2절, #30).

비전 LLM은 '판정만' 한다: 글꼴 분류(serif·sans·display·handwriting), 모서리 등급(0~2), 그림자 등급(0~2).
글꼴 후보는 LLM 답을 그대로 쓰지 않고 config/fonts.yaml 무료 풀에서 같은 분류로 고른다 (유료 글꼴 추천 방지).

LLM은 planner(#26)와 같은 공용 클라이언트(worker.llm)를 쓴다. 공급자·모델은 환경 변수 (PRD 15절).
get_judge()가 None이면 스크린샷 DNA의 글꼴·모양은 비워 두고 사용자가 확인 화면에서 고른다.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable

from pydantic import BaseModel, ValidationError

from worker.contracts.style import FontClass, RadiusGrade, ShadowGrade

PROMPT_VERSION = "vision-dna-v0"

PROMPT = """\
첨부한 웹 페이지 스크린샷의 시각 스타일을 판정하세요. 무엇이 쓰여 있는지, 배치가 어떤지는 답하지 마세요.

- font_class: 제목 글꼴의 분류. serif, sans, display, handwriting 중 하나
- radius: 카드·버튼 모서리. 0(각짐, 0~2px), 1(약간 둥금, 4~8px), 2(많이 둥금, 12px 이상)
- shadow: 카드 그림자. 0(없음), 1(약함), 2(강함)
- confidence: 0~1

판단할 수 없는 항목은 null로 두세요. JSON 한 개만 답하세요.
{"font_class": ..., "radius": ..., "shadow": ..., "confidence": ...}
"""


class VisionVerdict(BaseModel):
    font_class: FontClass | None = None
    radius: RadiusGrade | None = None
    shadow: ShadowGrade | None = None
    confidence: float | None = None


# (프롬프트, 이미지 바이트 목록) → 모델이 낸 텍스트
VisionJudge = Callable[[str, list[bytes]], str]

_JSON = re.compile(r"\{.*\}", re.S)


def parse_verdict(text: str) -> VisionVerdict | None:
    """모델 답에서 JSON을 꺼내 검증한다. 형식이 틀리면 None (14.9절: 스키마 검증 실패 시 재요청은 호출부에서)."""
    m = _JSON.search(text or "")
    if not m:
        return None
    try:
        return VisionVerdict.model_validate(json.loads(m.group(0)))
    except (json.JSONDecodeError, ValidationError):
        return None


def judge_style(images: list[bytes], judge: VisionJudge | None, retries: int = 2) -> VisionVerdict | None:
    if judge is None:
        return None
    for _ in range(retries + 1):
        verdict = parse_verdict(judge(PROMPT, images))
        if verdict is not None:
            return verdict
    return None


def get_judge() -> VisionJudge | None:
    """공용 LLM 클라이언트(worker.llm, planner와 같음)로 판정한다. LLM 설정이 없으면 None."""
    from worker.llm import get_client

    client = get_client()
    if client is None:
        return None
    return lambda prompt, images: client.complete(prompt, images=images, temperature=0)
