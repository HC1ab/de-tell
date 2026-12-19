"""CSS 패치 생성 (PRD 7절, 14.9절). 담당: #25

토큰 계획의 한 안을 원본 위에 덮어쓰는 스타일시트로 만든다.
- 원본 DOM 구조와 텍스트는 건드리지 않는다. !important 없이 선택자 우선순위로 덮는다
- 잠근 색·요소는 패치에서 뺀다
- 모든 변경은 Change(원인 포함)로 함께 돌려준다 (FR-14)

우선순위: 요소마다 수집기가 만든 고유 경로 선택자에 `:not(#detell-none)`을 붙여 id 우선순위를 올린다
(config/tokens.yaml patch.specificity_boost). 패치는 문서 맨 끝에 들어가므로 같은 우선순위면 패치가 이긴다.
- 덮는 값은 요소의 기본 상태 값이라 원본의 :hover 규칙보다 우선한다. 그래서 배경색을 바꾼 버튼·링크에는
  새 색의 밝기만 조금 옮긴 :hover·:focus-visible 색을 따로 넣어 마우스·키보드 반응을 남긴다 (8절 최소 품질 기준)
- 인라인 style 속성은 스타일시트로 덮을 수 없다. 그 요소는 CssPatch.inline에 '이 속성값만 바꾼다'로 남기고
  (14.9절), 렌더러가 style 속성의 그 값만 바꾼다. 내보내기는 직접 고칠 곳으로 안내한다
- 원본 스타일시트의 !important 선언은 덮지 않는다 (!important를 쓰지 않는 원칙). 그 요소는 원래 값으로 남는다

웹 글꼴: 새 글꼴이 무료 글꼴 풀(config/fonts.yaml)에 있으면 패치 맨 앞에 Google Fonts @import를 넣는다.
불러오지 않으면 렌더 화면과 사용자 사이트 모두 기본 글꼴로 대체되어 고른 글꼴이 보이지 않는다.
글꼴마다 따로 불러와서 하나가 실패해도 나머지는 적용된다. 굵기는 그 글꼴에 있는 것만 요청한다.

잠근 요소: 묶기에서 빠지므로 직접 바뀌지 않는다. 다만 color·font-family는 상속되므로, 바꾸는 속성이면
잠근 요소와 그 하위 요소에 원본 계산값을 다시 적어 부모 쪽 변경이 내려오지 않게 한다.
"""

from __future__ import annotations

from urllib.parse import quote_plus

from coloraide import Color

from worker.collector.schema import StyleTree
from worker.contracts.selection import Locks
from worker.contracts.tokens import Change, CssPatch, InlineEdit, TokenRole, TokenSet, Variant
from worker.tokens.bind import bindings, locked_ids
from worker.utils.config import load_yaml
from worker.utils.css import first_font, inline_decl, is_interactive
from worker.utils.style_axes import oklch_raw

_INHERITED = ("color", "font-family")


def boost(selector: str) -> str:
    cfg = load_yaml("tokens.yaml")["patch"]
    return selector + f":not(#{cfg['boost_id']})" * cfg["specificity_boost"]


def font_imports(values: list[str]) -> list[str]:
    """font-family 값들 중 무료 글꼴 풀에 있는 첫 글꼴을 불러오는 @import 줄."""
    cfg = load_yaml("tokens.yaml")["patch"]
    pool = {f["family"].lower(): f for f in load_yaml("fonts.yaml").get("pool") or []}
    out: list[str] = []
    for value in values:
        entry = pool.get(first_font(value).lower())
        if entry is None:
            continue
        weights = [w for w in entry.get("weights") or [400] if w in cfg["font_weights"]] or [400]
        family = quote_plus(entry["family"]) + ":wght@" + ";".join(str(w) for w in weights)
        line = f'@import url("{cfg["font_css_url"]}?family={family}&display=swap");'
        if line not in out:
            out.append(line)
    return out


def hover_color(color: str) -> str:
    """상태 색: 밝은 색은 조금 어둡게, 어두운 색은 조금 밝게 (OKLCH 밝기만)."""
    o = oklch_raw(color)
    if o is None:
        return color
    cfg = load_yaml("tokens.yaml")["patch"]
    light, chroma, hue = o[0], o[1], o[2] or 0.0
    shift = cfg["state_lightness_shift"]
    light = light - shift if light >= cfg["state_dark_below"] else light + shift
    out = Color("oklch", [min(max(light, 0.0), 1.0), chroma, hue]).convert("srgb").fit(method="oklch-chroma")
    return out.to_string(hex=True)


def _new_values(original: TokenSet, variant: Variant) -> dict[TokenRole, str]:
    """실제로 바꿀 토큰: 원본에 있고, 잠기지 않았고, 값이 다르고, 원인이 있는 것."""
    out = {}
    for role, value in variant.tokens.items():
        tok = original.tokens.get(role)
        if tok is None or tok.locked or not variant.causes.get(role):
            continue
        if value.strip().lower() != tok.value.strip().lower():
            out[role] = value
    return out


def render_css(
    rules: dict[tuple[str, str], list[str]],
    states: dict[tuple[str, str], list[str]] | None = None,
    imports: list[str] | None = None,
) -> str:
    """(속성, 값) → 선택자 목록을 규칙으로. 같은 선언은 선택자를 묶는다.

    states는 :hover·:focus-visible 규칙, imports는 맨 앞에 와야 하는 @import 줄.
    """
    lines = list(imports or [])
    for (prop, value), sels in rules.items():
        lines.append(f"{', '.join(boost(s) for s in sels)} {{ {prop}: {value}; }}")
    for (prop, value), sels in (states or {}).items():
        targets = ", ".join(f"{boost(s)}{state}" for s in sels for state in (":hover", ":focus-visible"))
        lines.append(f"{targets} {{ {prop}: {value}; }}")
    return "\n".join(lines) + ("\n" if lines else "")


def build_patch(tree: StyleTree, original: TokenSet, variant: Variant, locks: Locks) -> CssPatch:
    new = _new_values(original, variant)
    if not new:
        return CssPatch(css="")

    rules: dict[tuple[str, str], list[str]] = {}
    changes: list[Change] = []
    inline: list[InlineEdit] = []
    states: dict[tuple[str, str], list[str]] = {}
    for b in bindings(tree, original, locks):
        after = new.get(b.role)
        if after is None:
            continue
        rules.setdefault((b.property, after), []).append(b.selector)
        node = tree.by_selector(b.selector)
        if node is not None and b.property == "background-color" and is_interactive(node):
            states.setdefault((b.property, hover_color(after)), []).append(b.selector)
        if node is not None and (decl := inline_decl(node, b.property)) is not None:
            inline.append(
                InlineEdit(selector=b.selector, property=b.property, value=after, important=decl.important)
            )
        changes.append(
            Change(
                cause=variant.causes[b.role][0],
                selector=b.selector,
                property=b.property,
                before=b.value,
                after=after,
            )
        )

    changed_props = {prop for prop, _ in rules}
    pinned = [p for p in _INHERITED if p in changed_props]
    if pinned and locks.selectors:
        locked = locked_ids(tree, locks.selectors)
        for n in tree.nodes:
            if n.id not in locked:
                continue
            for prop in pinned:
                if value := n.styles.get(prop):
                    rules.setdefault((prop, value), []).append(n.selector)

    fonts = font_imports([v for r, v in new.items() if r in (TokenRole.FONT_HEADING, TokenRole.FONT_BODY)])
    return CssPatch(css=render_css(rules, states, fonts), changes=changes, inline=inline)
