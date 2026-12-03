"""계산된 스타일 트리 스키마 (공통 인터페이스).

신호 검사기(#10~), 토큰 묶기(#25), 보존 검증(#28), 참고 디자인 추출(#29)이 모두 이 구조를 입력으로 쓴다.
필드를 바꿀 때는 SCHEMA_VERSION을 올리고 collector/README.md를 함께 고친다.
"""

from __future__ import annotations

from functools import cached_property

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = 1

# 요소마다 기록하는 계산된 스타일 속성. 신호 판정·토큰 묶기에 필요한 것만 고른다.
# 여기에 추가하면 extract.js가 자동으로 함께 읽는다.
STYLE_PROPS: tuple[str, ...] = (
    # 박스·배치
    "display", "visibility", "opacity", "position", "z-index", "overflow",
    "width", "height",
    "margin-top", "margin-right", "margin-bottom", "margin-left",
    "padding-top", "padding-right", "padding-bottom", "padding-left",
    "flex-direction", "justify-content", "align-items", "gap",
    "grid-template-columns",
    # 색·배경
    "color", "background-color", "background-image", "background-clip", "-webkit-background-clip",
    "-webkit-text-fill-color",
    # 글꼴
    "font-family", "font-size", "font-weight", "font-style", "line-height",
    "letter-spacing", "text-transform", "text-align", "text-decoration-line",
    # 테두리·모양
    "border-top-width", "border-right-width", "border-bottom-width", "border-left-width",
    "border-top-style", "border-right-style", "border-bottom-style", "border-left-style",
    "border-top-color", "border-right-color", "border-bottom-color", "border-left-color",
    "border-top-left-radius", "border-top-right-radius",
    "border-bottom-right-radius", "border-bottom-left-radius",
    "box-shadow", "outline-style",
    # 효과·움직임
    "backdrop-filter", "filter", "transform",
    "animation-name", "animation-duration", "transition-property", "transition-duration",
    # SVG 아이콘
    "fill", "stroke", "stroke-width",
)  # fmt: skip

# ::before·::after는 content가 있을 때만, 아래 속성만 기록한다 (장식 테두리·번호 등).
PSEUDO_PROPS: tuple[str, ...] = (
    "content", "display", "position", "width", "height", "color",
    "background-color", "background-image",
    "border-top-width", "border-left-width", "border-top-color", "border-left-color",
    "border-top-left-radius", "box-shadow",
)  # fmt: skip


class Viewport(BaseModel):
    name: str
    width: int
    height: int
    is_mobile: bool = False


DESKTOP = Viewport(name="desktop", width=1440, height=900)
MOBILE = Viewport(name="mobile", width=390, height=844, is_mobile=True)


class BBox(BaseModel):
    """문서 기준 좌표(CSS px). 스크롤 위치와 무관하다."""

    x: float
    y: float
    w: float
    h: float


class StyleNode(BaseModel):
    id: int = Field(description="트리 안에서의 순번 (문서 순서)")
    parent: int | None = Field(description="부모 노드 id, html은 None")
    depth: int
    tag: str = Field(description="소문자 태그 이름 (svg 하위는 원래 대소문자)")
    selector: str = Field(description="document.querySelector로 이 요소 하나만 찾는 CSS 경로")
    text: str = Field("", description="이 요소에 직접 속한 텍스트(자식 요소 텍스트 제외), 공백 정리")
    bbox: BBox
    visible: bool = Field(description="display·visibility·크기 기준. opacity는 styles에서 따로 본다")
    attrs: dict[str, str] = Field(
        default_factory=dict, description="id·class·role·href·src·alt·type·style·aria-*·data-aos*"
    )
    styles: dict[str, str] = Field(
        default_factory=dict, description="STYLE_PROPS의 계산값 (숨은 요소는 일부)"
    )
    pseudo: dict[str, dict[str, str]] = Field(
        default_factory=dict, description="'before'·'after' → PSEUDO_PROPS"
    )


class FontFace(BaseModel):
    family: str
    weight: str
    style: str


class Stylesheet(BaseModel):
    href: str | None = Field(description="외부 시트 URL, 인라인 <style>이면 None")
    readable: bool = Field(description="교차 출처라 규칙을 못 읽으면 False")


class PageInfo(BaseModel):
    url: str
    final_url: str
    title: str
    lang: str
    viewport: Viewport
    doc_width: float
    doc_height: float
    root_vars: dict[str, str] = Field(description=":root·html에 선언된 CSS 변수의 계산값 (S13 판정용)")
    fonts: list[FontFace] = Field(description="실제로 로드된 웹 글꼴")
    stylesheets: list[Stylesheet]


class StyleTree(BaseModel):
    model_config = ConfigDict(ignored_types=(cached_property,))

    schema_version: int = SCHEMA_VERSION
    page: PageInfo
    nodes: list[StyleNode]

    @cached_property
    def _children(self) -> dict[int, list[int]]:
        out: dict[int, list[int]] = {}
        for n in self.nodes:
            if n.parent is not None:
                out.setdefault(n.parent, []).append(n.id)
        return out

    @cached_property
    def _by_selector(self) -> dict[str, StyleNode]:
        return {n.selector: n for n in self.nodes}

    def children(self, node_id: int) -> list[StyleNode]:
        return [self.nodes[i] for i in self._children.get(node_id, [])]

    def by_selector(self, selector: str) -> StyleNode | None:
        return self._by_selector.get(selector)

    def find(self, tag: str) -> list[StyleNode]:
        return [n for n in self.nodes if n.tag == tag]
