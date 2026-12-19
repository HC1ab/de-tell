"""내보내기 (#36, FR-20: 패치를 빼면 원본과 동일하게 복원)."""

import io
import json
import zipfile

import pytest

from worker.collector.upload import read_zip
from worker.export import PATCH_LINK, ExportInput, build_export, insert_patch_link, remove_patch_link

CSS = "h1 { color: rgb(1, 2, 3); }"
TOKENS = {"color": {"primary": {"$type": "color", "$value": "#010203"}}}
SOURCE = (
    "<!doctype html><html><head><link rel=stylesheet href=site.css></head><body><h1>원본</h1></body></html>"
)


def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for k, v in files.items():
            zf.writestr(k, v)
    return buf.getvalue()


def _open(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        return {n: zf.read(n) for n in zf.namelist()}


@pytest.mark.parametrize(
    "html",
    [
        SOURCE.encode(),
        b"<html><BODY>no close tag",  # </body> 없음 → 맨 끝
        b"<p>fragment</p></HTML>",
        "<html><body><h1>한글 EUC-KR</h1></body></html>".encode("euc-kr"),  # 다른 인코딩도 바이트 그대로
    ],
)
def test_patch_link_roundtrip_is_byte_exact(html):
    patched = insert_patch_link(html)
    assert patched.count(PATCH_LINK) == 1
    assert remove_patch_link(patched) == html  # FR-20


def test_link_goes_before_body_close():
    out = insert_patch_link(SOURCE.encode())
    assert out.index(PATCH_LINK) < out.lower().index(b"</body>")
    assert out.index(PATCH_LINK) > out.index(b"site.css")  # 원본 스타일시트보다 뒤


def test_zip_project_export_keeps_uploaded_files():
    upload = _zip(
        {
            "mysite/index.html": SOURCE.encode(),
            "mysite/site.css": b"h1{color:red}",
            "mysite/img/a.png": b"png",
        }
    )
    files = _open(
        build_export(ExportInput(kind="zip", label="balanced", css=CSS, tokens=TOKENS, upload_zip=upload))
    )
    assert files["detell-patch.css"].decode() == CSS
    assert json.loads(files["tokens.json"]) == TOKENS
    assert files["site/mysite/detell-patch.css"].decode() == CSS  # 진입 HTML 옆
    assert files["site/mysite/site.css"] == b"h1{color:red}" and files["site/mysite/img/a.png"] == b"png"
    assert remove_patch_link(files["site/mysite/index.html"]) == SOURCE.encode()  # 빼면 원본
    assert "site/mysite/index.html" in files["README.md"].decode()


def test_url_project_export_has_preview():
    files = _open(
        build_export(
            ExportInput(
                kind="url", label="bold", css=CSS, tokens=TOKENS, dom=SOURCE, final_url="https://ex.com/a/"
            )
        )
    )
    preview = files["preview.html"].decode()
    assert '<base href="https://ex.com/a/">' in preview
    assert preview.index('<style id="detell-patch">') < preview.index("</body>") and CSS in preview
    assert "site/" not in "".join(files)  # URL 프로젝트는 사이트 파일이 없다


def test_expired_originals_still_give_patch_and_tokens():
    files = _open(build_export(ExportInput(kind="url", label="bold", css=CSS, tokens=TOKENS)))
    assert set(files) == {"detell-patch.css", "tokens.json", "README.md", "SKILL.md", "DESIGN.md"}
    assert "24시간" in files["README.md"].decode()


def test_exported_site_really_applies_patch(_browser):
    """내보낸 사이트를 실제로 띄우면 패치가 먹고, 링크 한 줄을 빼면 원본 스타일로 돌아온다."""
    from worker.collector.schema import DESKTOP
    from worker.collector.snapshot import capture_url

    upload = _zip({"index.html": SOURCE.encode(), "site.css": b"h1 { color: rgb(255, 0, 0); }"})
    files = _open(
        build_export(ExportInput(kind="zip", label="balanced", css=CSS, tokens=TOKENS, upload_zip=upload))
    )
    site_files = {k.removeprefix("site/"): v for k, v in files.items() if k.startswith("site/")}

    def h1_color(fs: dict[str, bytes]) -> str:
        site = read_zip(_zip(fs))
        tree = (
            capture_url(site.entry_url, site=site, browser=_browser, viewports=(DESKTOP,))
            .captures["desktop"]
            .tree
        )
        return next(n for n in tree.nodes if n.tag == "h1").styles["color"]

    assert h1_color(site_files) == "rgb(1, 2, 3)"  # 패치 적용
    reverted = site_files | {"index.html": remove_patch_link(site_files["index.html"])}
    assert h1_color(reverted) == "rgb(255, 0, 0)"  # 한 줄 빼면 원본


def test_link_goes_before_last_body_close():
    """스크립트 문자열 안의 '</body>'가 아니라 진짜 닫는 태그 앞에 넣는다 (JS 문자열에 줄바꿈이 들어가면 깨짐)."""
    html = b'<html><body><script>document.write("<p>a</p></body>");</script><h1>x</h1></body></html>'
    out = insert_patch_link(html)
    assert b'</body>");' in out  # 스크립트 안은 그대로
    assert out.index(PATCH_LINK) > out.index(b"<h1>x</h1>")
    assert remove_patch_link(out) == html


def test_preview_escapes_url_and_css():
    files = _open(
        build_export(
            ExportInput(kind="url", label="b", css="a::after{content:'</style><script>x</script>'}", tokens={},
                        dom="<html><head></head><body></body></html>", final_url='https://ex.com/"><script>alert(1)</script>')
        )
    )  # fmt: skip
    preview = files["preview.html"].decode()
    assert "<script>alert(1)</script>" not in preview and "&quot;" in preview
    assert preview.count("</style>") == 1  # 패치 안의 '</style'이 태그를 끊지 않음


def test_inline_values_are_listed_not_written_into_user_files():
    """인라인 style 값은 사용자 파일을 고치지 않고 README·json으로 안내, 미리보기에만 반영한다 (#25)."""
    from worker.contracts.tokens import InlineEdit
    from worker.export import INLINE_FILE

    edits = [
        InlineEdit(selector="html > body > a", property="background-color", value="#1f6f5c"),
        InlineEdit(selector="#x|y", property="color", value="#222222", important=True),
    ]
    files = _open(
        build_export(
            ExportInput(
                kind="zip",
                label="균형",
                css=CSS,
                tokens=TOKENS,
                upload_zip=_zip({"index.html": SOURCE.encode()}),
                inline=edits,
            )
        )
    )
    assert files["site/index.html"] == insert_patch_link(SOURCE.encode())  # 원본은 링크 한 줄만
    assert b"!important" not in files["detell-patch.css"]
    assert json.loads(files[INLINE_FILE])[1] == {
        "selector": "#x|y",
        "property": "color",
        "value": "#222222",
        "important": True,
    }
    readme = files["README.md"].decode()
    assert "직접 고칠 곳" in readme and "`html > body > a` | `background-color` | `#1f6f5c`" in readme
    assert "#x\\|y" in readme  # 표가 깨지지 않게

    url = _open(
        build_export(ExportInput(kind="url", label="균형", css=CSS, tokens=TOKENS, dom=SOURCE, inline=edits))
    )
    preview = url["preview.html"].decode()
    assert "html > body > a { background-color: #1f6f5c !important; }" in preview
    assert url["detell-patch.css"].decode() == CSS


def test_no_inline_section_without_inline_values():
    files = _open(build_export(ExportInput(kind="url", label="균형", css=CSS, tokens=TOKENS, dom=SOURCE)))
    assert "직접 고칠 곳" not in files["README.md"].decode() and "detell-inline.json" not in files
