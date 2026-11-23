"""AI 도구용 스킬 파일 (FR-21, #53).

사용자가 나중에 AI 빌더(바이브 코딩 도구)로 페이지를 늘려도 같은 스타일이 유지되도록, 확정 토큰과 '피할 것' 목록을
두 파일로 만든다. 내보내기 묶음(#36)에 같이 들어간다.

- `SKILL.md`: AI 도구가 읽는 규칙 파일 (머리말 + 지시). 새 페이지·섹션을 만들 때 먼저 읽게 한다
- `DESIGN.md`: 사람이 읽는 디자인 규칙 문서 + 바로 붙여 쓰는 CSS 변수

'피할 것'은 config/signals.yaml(17개 신호)과 config/cliches.yaml(새 클리셰 군집)에서 읽는다. 설정이 바뀌면 같이 바뀐다.
"""

from __future__ import annotations

from worker.utils.config import load_yaml

# 토큰 역할 → 사람이 읽는 쓰임새 (contracts.tokens.TokenRole과 맞춘다)
ROLE_USAGE = {
    "color.primary": "주요 버튼·링크",
    "color.accent": "강조 (한 화면에 한두 곳)",
    "color.background": "페이지 배경",
    "color.surface": "카드·섹션 면",
    "color.text": "본문 글자",
    "color.text-muted": "보조 글자·설명",
    "color.border": "구분선·테두리",
    "font.heading": "제목 글꼴",
    "font.body": "본문 글꼴",
    "radius.card": "카드 모서리",
    "radius.button": "버튼 모서리",
    "shadow.card": "카드 그림자",
}
GROUP_TITLE = {"color": "색", "font": "글꼴", "radius": "모서리", "shadow": "그림자"}


def _flatten(tokens: dict) -> list[tuple[str, str]]:
    """DTCG {"color": {"primary": {"$value": ...}}} → [("color.primary", value)]. 역할 순서는 ROLE_USAGE 기준."""
    out = []
    for group, items in (tokens or {}).items():
        for name, tok in (items or {}).items():
            value = tok.get("$value") if isinstance(tok, dict) else None
            if value is not None:
                out.append((f"{group}.{name}", str(value)))
    order = {role: i for i, role in enumerate(ROLE_USAGE)}
    return sorted(out, key=lambda rv: (order.get(rv[0], len(order)), rv[0]))


def css_var(role: str) -> str:
    return "--" + role.replace(".", "-")


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def avoid_lists() -> tuple[list[str], list[str]]:
    """(신호 목록, 클리셰 목록). 각 항목은 사람이 읽는 한 줄."""
    signals = [
        f"{sid} {spec['name']}" for sid, spec in (load_yaml("signals.yaml").get("signals") or {}).items()
    ]
    clusters = [
        c["name"] for c in (load_yaml("cliches.yaml").get("clusters") or {}).values() if c.get("name")
    ]
    return signals, clusters


def build_skill_md(tokens: dict, label: str) -> str:
    rows = _flatten(tokens)
    signals, clusters = avoid_lists()
    lines = [
        "---",
        "name: site-style",
        "description: 이 사이트의 확정 디자인 토큰과 피해야 할 AI 기본값. 페이지·섹션·컴포넌트를 새로 만들거나 고칠 때 먼저 읽고 따른다.",
        "---",
        "",
        "# 이 사이트의 스타일 규칙",
        "",
        f"de-tell로 다듬은 스타일({label} 안)이다. 새로 만드는 화면도 아래 값만 써서 지금 사이트와 같은 인상을 유지한다.",
        "",
        "## 반드시 지킬 것",
        "",
        "- 색·글꼴·모서리·그림자는 **아래 토큰 값만** 쓴다. 비슷한 다른 값을 새로 만들지 않는다",
        "- 가능하면 값을 직접 쓰지 말고 CSS 변수(`var(--color-primary)` 등)로 쓴다. 변수 정의는 `DESIGN.md`에 있다",
        "- 기존 페이지의 배치·문구·이미지는 바꾸지 않는다",
        "",
        "## 토큰",
        "",
    ]
    if rows:
        lines += ["| 역할 | CSS 변수 | 값 | 쓰는 곳 |", "| --- | --- | --- | --- |"]
        lines += [
            f"| {role} | `{css_var(role)}` | `{_cell(value)}` | {ROLE_USAGE.get(role, '')} |"
            for role, value in rows
        ]
    else:
        lines.append("(확정된 토큰이 없습니다)")
    lines += [
        "",
        "## 피할 것",
        "",
        "아무도 고르지 않은 AI 도구의 기본값이다. 아래 패턴은 쓰지 않는다.",
        "",
        *[f"- {s}" for s in signals],
        "",
        "'덜 AI처럼' 고칠 때 다시 몰리기 쉬운 조합도 피한다:",
        "",
        *[f"- {c}" for c in clusters],
        "",
    ]
    return "\n".join(lines)


def build_design_md(tokens: dict, label: str) -> str:
    rows = _flatten(tokens)
    lines = [
        f"# 디자인 규칙 ({label} 안)",
        "",
        "de-tell이 확정한 디자인 토큰입니다. 새 화면을 만들 때 이 값을 기준으로 씁니다.",
        "",
    ]
    groups: dict[str, list[tuple[str, str]]] = {}
    for role, value in rows:
        groups.setdefault(role.split(".", 1)[0], []).append((role, value))
    for group, items in groups.items():
        lines += [f"## {GROUP_TITLE.get(group, group)}", "", "| 역할 | 값 | 쓰는 곳 |", "| --- | --- | --- |"]
        lines += [f"| `{role}` | `{_cell(value)}` | {ROLE_USAGE.get(role, '')} |" for role, value in items]
        lines.append("")
    lines += [
        "## CSS 변수",
        "",
        "스타일시트 맨 위에 붙여 넣고 `var(--color-primary)`처럼 씁니다.",
        "",
        "```css",
        ":root {",
        *[f"  {css_var(role)}: {value};" for role, value in rows],
        "}",
        "```",
        "",
        "AI 도구에는 `SKILL.md`를 함께 넘기면 피해야 할 패턴까지 지킵니다.",
        "",
    ]
    return "\n".join(lines)
