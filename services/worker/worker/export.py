"""내보내기 묶음 (FR-20, #36). 브라우저 없이 만든다 (API가 바로 부른다).

사용자가 가져가는 핵심은 **자기 사이트에 붙일 패치**다.

| 파일 | URL 프로젝트 | zip 프로젝트 |
| --- | --- | --- |
| `detell-patch.css` | ✓ | ✓ (진입 HTML 옆) |
| `tokens.json` | ✓ (W3C 디자인 토큰) | ✓ |
| `README.md` | 적용 방법 | 적용 방법 |
| `SKILL.md`·`DESIGN.md` | AI 도구용 규칙·디자인 규칙 (#53) | ✓ |
| `detell-inline.json` | 인라인 style이라 패치로 못 덮는 값 (있을 때만, README에 표로 안내) | ✓ |
| 수정 HTML | `preview.html`: 수집한 화면 + 패치 (확인용) | **올린 파일 그대로** + 진입 HTML에 `<link>` 한 줄 |

- 원본은 한 글자도 바꾸지 않는다. 진입 HTML에 패치 링크 **한 줄만 넣고**, 그 줄을 빼면 원본과 바이트까지 같다 (FR-20)
- 바이트 단위로 넣어서 EUC-KR 같은 다른 인코딩 HTML도 깨지지 않는다
- 인라인 style 값(CssPatch.inline)은 스타일시트로 덮을 수 없다. 사용자 파일은 고치지 않고 README에 직접 고칠 곳을
  안내한다. 확인용 preview.html에만 그 값을 !important 규칙으로 넣어 생성 화면과 같게 보이게 한다
"""

from __future__ import annotations

import io
import json
import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from html import escape

from worker.collector.upload import read_zip
from worker.contracts.tokens import InlineEdit
from worker.skill_file import build_design_md, build_skill_md

PATCH_FILE = "detell-patch.css"
INLINE_FILE = "detell-inline.json"
README_INLINE_MAX = 40  # README 표에 보여 줄 최대 줄 수. 전체는 INLINE_FILE
PATCH_LINK = b'<link rel="stylesheet" href="detell-patch.css" data-detell-patch>\n'
_BODY_CLOSE = re.compile(rb"</body\s*>", re.IGNORECASE)
_HTML_CLOSE = re.compile(rb"</html\s*>", re.IGNORECASE)
_HEAD_OPEN = re.compile(rb"<head\b[^>]*>", re.IGNORECASE)


def _last(pattern: re.Pattern, html: bytes) -> re.Match | None:
    """마지막으로 나오는 위치. 스크립트 문자열 안의 '</body>'(document.write 등)를 진짜 닫는 태그로 착각하지 않게."""
    found = None
    for found in pattern.finditer(html):  # noqa: B007
        pass
    return found


def _insert_at_end(html: bytes, snippet: bytes) -> bytes:
    """마지막 </body> 바로 앞(없으면 마지막 </html> 앞, 그것도 없으면 맨 끝)에 넣는다."""
    m = _last(_BODY_CLOSE, html) or _last(_HTML_CLOSE, html)
    at = m.start() if m else len(html)
    return html[:at] + snippet + html[at:]


def insert_patch_link(html: bytes) -> bytes:
    """패치 링크 한 줄을 문서 끝(</body> 앞)에 넣는다.

    문서 맨 끝 쪽이라 원본의 어떤 스타일시트보다 나중에 적용된다 (같은 우선순위면 패치가 이김).
    """
    return _insert_at_end(html, PATCH_LINK)


def remove_patch_link(html: bytes) -> bytes:
    """insert_patch_link의 반대. 결과는 원본과 바이트까지 같다."""
    return html.replace(PATCH_LINK, b"", 1)


def preview_css(css: str, inline: list[InlineEdit]) -> str:
    """확인용 미리보기 CSS. 인라인 값은 스타일시트로 이기려면 !important가 필요하다 (사용자 패치에는 넣지 않음)."""
    if not inline:
        return css
    rules = [f"{e.selector} {{ {e.property}: {e.value} !important; }}" for e in inline]
    return css + "/* 미리보기 전용: 인라인 style 값 (README '직접 고칠 곳') */\n" + "\n".join(rules) + "\n"


def _preview_html(dom: str, final_url: str | None, css: str) -> bytes:
    """수집한 화면(스크립트 실행 뒤 DOM)에 패치를 넣은 확인용 HTML. 상대 경로는 원래 사이트를 가리키게 한다."""
    html = dom.encode("utf-8")
    if final_url and final_url.startswith(("http://", "https://")):
        base = f'<base href="{escape(final_url, quote=True)}">'.encode()
        m = _HEAD_OPEN.search(html)
        html = html[: m.end()] + base + html[m.end() :] if m else base + html
    # 패치 CSS에 '</style>'이 들어 있어도 태그가 끊기지 않게
    safe_css = css.replace("</style", "<\\/style").encode("utf-8")
    return _insert_at_end(html, b'<style id="detell-patch">\n' + safe_css + b"\n</style>\n")


def _inline_section(inline: list[InlineEdit]) -> list[str]:
    if not inline:
        return []
    lines = [
        "",
        "## 직접 고칠 곳 (인라인 스타일)",
        "",
        '아래 요소는 HTML의 `style="..."`에 값이 직접 적혀 있어 CSS 패치로 바꿀 수 없습니다.',
        "원본 코드에서 해당 요소의 그 속성값만 아래 값으로 바꾸세요. 고치지 않으면 그 부분만 원래 모습으로 남습니다.",
        "",
        "| 요소 (CSS 선택자) | 속성 | 바꿀 값 |",
        "| --- | --- | --- |",
    ]
    for e in inline[:README_INLINE_MAX]:
        sel = e.selector.replace("|", "\\|")
        lines.append(f"| `{sel}` | `{e.property}` | `{e.value}` |")
    if len(inline) > README_INLINE_MAX:
        lines.append(f"\n외 {len(inline) - README_INLINE_MAX}곳은 `{INLINE_FILE}`에 있습니다.")
    return lines


def _readme(kind: str, entry: str | None, label: str, expired: bool, inline: list[InlineEdit] = ()) -> str:
    lines = [
        f"# de-tell 패치 ({label})",
        "",
        "AI 티가 나는 스타일만 고친 CSS 패치입니다. 배치·문구·이미지는 그대로입니다.",
        "",
        "## 적용 방법",
        "",
        "사이트의 모든 페이지에서 **기존 스타일시트보다 뒤**에 아래 한 줄을 넣고 `detell-patch.css`를 같은 폴더에 올리세요.",
        "`</body>` 바로 앞이 가장 안전합니다.",
        "",
        "```html",
        PATCH_LINK.decode().strip(),
        "```",
        "",
        "**되돌리기:** 이 한 줄을 지우면 원래 모습으로 돌아갑니다.",
        "",
        "## 들어 있는 파일",
        "",
        f"- `{PATCH_FILE}`: 패치",
        "- `tokens.json`: 색·글꼴·모서리·그림자 값 (W3C 디자인 토큰 형식). 다른 도구나 AI 빌더에 그대로 넘길 수 있습니다",
        "- `SKILL.md`: AI 빌더(바이브 코딩 도구)용 규칙 파일. 새 페이지를 만들 때 함께 넘기면 같은 스타일을 유지하고 AI 티 패턴을 피합니다",
        "- `DESIGN.md`: 디자인 규칙과 바로 붙여 쓰는 CSS 변수",
    ]
    if inline:
        lines.append(f"- `{INLINE_FILE}`: 직접 고칠 인라인 스타일 값 전체 (아래 '직접 고칠 곳')")
    if kind == "zip" and entry:
        lines.append(f"- `site/`: 올리신 파일 그대로. `site/{entry}`에만 위 한 줄을 넣었습니다")
    elif not expired:
        lines.append(
            "- `preview.html`: 수집한 화면에 패치를 적용한 확인용 페이지 (실제 사이트 파일이 아닙니다)"
        )
    if expired:
        lines += ["", "> 원본은 24시간 뒤 삭제되어 미리보기·수정한 파일은 들어 있지 않습니다."]
    lines += _inline_section(list(inline))
    return "\n".join(lines) + "\n"


@dataclass
class ExportInput:
    kind: str  # "url" | "zip"
    label: str
    css: str
    tokens: dict  # DTCG
    dom: str | None = None  # URL 프로젝트: 수집한 데스크톱 DOM (원본 만료면 None)
    final_url: str | None = None
    upload_zip: bytes | None = None  # zip 프로젝트: 올린 zip (원본 만료면 None)
    inline: list[InlineEdit] = field(default_factory=list)  # 패치로 못 덮는 인라인 값


def build_export(inp: ExportInput) -> bytes:
    buf = io.BytesIO()
    entry: str | None = None
    expired = (inp.kind == "url" and inp.dom is None) or (inp.kind == "zip" and inp.upload_zip is None)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(PATCH_FILE, inp.css)
        zf.writestr("tokens.json", json.dumps(inp.tokens, ensure_ascii=False, indent=2))
        zf.writestr("SKILL.md", build_skill_md(inp.tokens, inp.label))  # FR-21
        zf.writestr("DESIGN.md", build_design_md(inp.tokens, inp.label))
        if inp.inline:
            data = [e.model_dump() for e in inp.inline]
            zf.writestr(INLINE_FILE, json.dumps(data, ensure_ascii=False, indent=2))
        if inp.kind == "zip" and inp.upload_zip is not None:
            site = read_zip(inp.upload_zip)
            entry = site.entry
            for path, data in site.files.items():
                zf.writestr(f"site/{path}", insert_patch_link(data) if path == entry else data)
            zf.writestr(f"site/{posixpath.join(posixpath.dirname(entry), PATCH_FILE)}", inp.css)
        elif inp.kind == "url" and inp.dom is not None:
            zf.writestr(
                "preview.html", _preview_html(inp.dom, inp.final_url, preview_css(inp.css, inp.inline))
            )
        zf.writestr("README.md", _readme(inp.kind, entry, inp.label, expired, inp.inline))
    return buf.getvalue()
