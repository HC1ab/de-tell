"""토큰·토큰 계획·CSS 패치·변경 내역 (PRD 8절, 14.3절 restyles·changes 테이블).

흐름:  원본 스타일 트리 --bind--> TokenSet(원본)  --planner--> TokenPlan(3안의 TokenSet)
       --rules·patch--> CssPatch(안별) + Change 목록
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class TokenRole(StrEnum):
    """역할 토큰 이름. 필요하면 추가하되 planner 프롬프트 스키마와 함께 바꾼다."""

    # 색
    PRIMARY = "color.primary"
    ACCENT = "color.accent"
    BACKGROUND = "color.background"
    SURFACE = "color.surface"
    TEXT = "color.text"
    TEXT_MUTED = "color.text-muted"
    BORDER = "color.border"
    # 글꼴
    FONT_HEADING = "font.heading"
    FONT_BODY = "font.body"
    # 모양
    RADIUS_CARD = "radius.card"
    RADIUS_BUTTON = "radius.button"
    SHADOW_CARD = "shadow.card"


class Token(BaseModel):
    """W3C 디자인 토큰(DTCG)의 최소 형태. $type은 color·fontFamily·dimension·shadow."""

    role: TokenRole
    type: str = Field(description="DTCG $type")
    value: str = Field(description="CSS 값 그대로. 예: '#1f6f5c', 'Gowun Dodum, sans-serif', '8px'")
    selectors: list[str] = Field(default_factory=list, description="이 토큰이 묶은 원본 요소 (bind 결과)")
    locked: bool = False


class TokenSet(BaseModel):
    tokens: dict[TokenRole, Token]

    def to_dtcg(self) -> dict:
        """내보내기(#36)용 DTCG JSON."""
        out: dict = {}
        for role, t in self.tokens.items():
            group, name = role.value.split(".", 1)
            out.setdefault(group, {})[name] = {"$type": t.type, "$value": t.value}
        return out


class CauseType(StrEnum):
    SIGNAL = "signal"  # 신호 ID (S01 등)
    USER_CHOICE = "user_choice"  # mood·preset·reference.color 등


class Cause(BaseModel):
    type: CauseType
    id: str


class Variant(BaseModel):
    """토큰 계획의 한 안. LLM은 이 모양의 JSON만 낸다 (CSS를 직접 쓰지 않음, 9절)."""

    label: str = Field(description="conservative·balanced·bold (보수적·균형·과감)")
    probability: float = Field(ge=0, le=1, description="Verbalized Sampling 확률")
    tokens: dict[TokenRole, str] = Field(description="바꿀 토큰의 새 값만")
    causes: dict[TokenRole, list[Cause]] = Field(description="토큰마다 변경 원인. 원인 없는 변경은 버린다")


class TokenPlan(BaseModel):
    variants: list[Variant] = Field(min_length=1, max_length=3)
    prompt_version: str
    model_version: str
    violations: list[str] = Field(
        default_factory=list,
        description="계획 중 버리거나 다시 요청한 이유 (형식 위반율 지표, 9절 튜닝). 비어 있으면 첫 응답이 그대로 통과",
    )


class Change(BaseModel):
    """변경 내역 한 줄 (FR-14). 화면에서 항목 단위로 되돌릴 수 있게 한다."""

    cause: Cause
    selector: str
    property: str
    before: str
    after: str


class InlineEdit(BaseModel):
    """인라인 style 속성에 적힌 값 하나를 바꾼다 (14.9절 '불가피하면 해당 속성값만 바꾼다').

    인라인 스타일은 !important 없이는 스타일시트로 덮을 수 없어서, 렌더러가 그 요소의 style 속성에서
    이 속성값만 바꾼다. 내보내기에서는 사용자가 직접 고칠 곳으로 안내한다.
    """

    selector: str
    property: str = Field(description="CSS 속성 (예: background-color). 인라인 축약형도 이 속성으로 덮인다")
    value: str
    important: bool = Field(False, description="원본 인라인 선언이 !important였으면 그대로 유지")


class SuggestionKind(StrEnum):
    """CSS로 고치지 않고 사용자에게 제안만 하는 것 (7절 '콘텐츠는 제안만', 8절 신호별 수정 규칙)."""

    COPY = "copy"  # S17 상투 문구 → 대안 문장
    UNSOURCED_NUMBER = "unsourced_number"  # S17 출처 없는 수치 (표시만)
    REMOVE_LABEL = "remove_label"  # S08 제목 위 눈썹 라벨 삭제
    STAT_BANNER = "stat_banner"  # S14 통계 배너
    EMOJI = "emoji"  # S15 이모지 아이콘 교체
    LAYOUT = "layout"  # S10 등 배치를 바꾸면 나아지는 경우 (FR-25)


class Suggestion(BaseModel):
    """제안 한 건. 페이지는 바꾸지 않는다."""

    signal: str = Field(description="원인 신호 ID (S17 등)")
    kind: SuggestionKind
    selector: str
    text: str = Field("", description="해당 원문 (문장·라벨). 없으면 빈 문자열")
    match: str = Field("", description="걸린 표현 (상투 문구·수치)")
    message: str = Field(description="사람이 읽는 제안 한 줄")
    alternatives: list[str] = Field(default_factory=list, description="대안 문장 (LLM 판정을 켜면 채운다)")


class CssPatch(BaseModel):
    """원본 위에 덮어쓰는 스타일시트. 빼면 원본으로 돌아온다 (7절)."""

    css: str
    changes: list[Change] = Field(default_factory=list)
    inline: list[InlineEdit] = Field(default_factory=list, description="스타일시트로 덮을 수 없는 인라인 값")
    suggestions: list[Suggestion] = Field(
        default_factory=list, description="고치지 않고 제안만 하는 것 (수정 규칙 #38이 채운다)"
    )
