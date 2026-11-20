"""zip 업로드 수집 (#9)."""

import io
import stat
import zipfile

import pytest

from worker.collector.upload import MAX_FILES, ORIGIN, read_zip

PNG_1PX = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


def make_zip(files: dict[str, bytes | str], symlinks: tuple[str, ...] = ()) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            info = zipfile.ZipInfo(name)
            if name in symlinks:
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(info, data)
    return buf.getvalue()


SITE = {
    "mysite/index.html": """<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<link rel="stylesheet" href="css/style.css">
<link rel="stylesheet" href="/css/root.css">
</head><body>
<h1>업로드한 사이트</h1><img src="img/logo.png" alt="logo"><p class="lead">안녕하세요</p>
<script src="js/missing.js"></script>
<img src="http://127.0.0.1:9/secret.png" alt="internal">
<script>fetch("http://169.254.169.254/latest/meta-data/").catch(() => {});</script>
</body></html>""",
    "mysite/css/style.css": "h1 { color: rgb(10, 20, 30); }",
    "mysite/css/root.css": ".lead { letter-spacing: 2px; }",  # '/css/root.css'처럼 루트 기준으로 불러도 찾는다
    "mysite/img/logo.png": PNG_1PX,
    "mysite/notes.docx": b"x",  # 허용하지 않는 확장자는 빼고 진행
    "__MACOSX/mysite/._index.html": b"x",
}


# ───────────────────────── zip 검사 (브라우저 불필요) ─────────────────────────


def test_read_zip_picks_entry_and_skips_junk():
    site = read_zip(make_zip(SITE))
    assert site.entry == "mysite/index.html"
    assert site.entry_url == f"{ORIGIN}/mysite/index.html"
    assert "mysite/css/style.css" in site.files
    assert site.skipped == ["mysite/notes.docx"]
    assert not any(k.startswith("__MACOSX") for k in site.files)


@pytest.mark.parametrize(
    ("files", "entry"),
    [
        ({"index.html": "<p>", "sub/index.html": "<p>"}, "index.html"),  # 가장 얕은 index.html
        ({"a/b/index.html": "<p>", "a/page.html": "<p>"}, "a/b/index.html"),  # index.html 우선
        (
            {"site/about.html": "<p>", "site/home.html": "<p>"},
            "site/about.html",
        ),  # 없으면 가장 얕은 html, 이름순
        ({"win\\style\\index.html": "<p>"}, "win/style/index.html"),  # 윈도우식 경로
    ],
)
def test_entry_detection(files, entry):
    assert read_zip(make_zip(files)).entry == entry


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"not a zip", "INVALID_ZIP"),
        (make_zip({"../evil.html": "<p>"}), "UNSAFE_PATH"),
        (make_zip({"a/../../evil.html": "<p>"}), "UNSAFE_PATH"),
        (make_zip({"/etc/passwd.html": "<p>"}), "UNSAFE_PATH"),
        (make_zip({"C:/x/index.html": "<p>"}), "UNSAFE_PATH"),
        (make_zip({"index.html": "<p>", "link.css": "/etc/passwd"}, symlinks=("link.css",)), "UNSAFE_PATH"),
        (make_zip({"style.css": "a{}"}), "NO_HTML"),
        (make_zip({f"{i}.css": "" for i in range(MAX_FILES + 1)}), "TOO_MANY_FILES"),
    ],
)
def test_unsafe_or_invalid_zip_rejected(data, code):
    with pytest.raises(Exception) as e:
        read_zip(data)
    assert e.value.code == code


def test_zip_bomb_rejected(monkeypatch):
    from worker.collector import upload

    monkeypatch.setattr(upload, "MAX_TOTAL_BYTES", 1000)
    with pytest.raises(Exception) as e:
        read_zip(make_zip({"index.html": "<p>", "big.txt": "0" * 5000}))
    assert e.value.code == "ZIP_TOO_LARGE"


# ───────────────────────── 실제 수집 (Chromium) ─────────────────────────


@pytest.fixture(scope="module")
def captured(_browser):
    from worker.collector.snapshot import capture_url

    site = read_zip(make_zip(SITE))
    return site, capture_url(site.entry_url, site=site, browser=_browser)


def test_capture_uploaded_site(captured):
    site, snap = captured
    assert set(snap.captures) == {"desktop", "mobile"}
    assert snap.final_url == f"{ORIGIN}/mysite/index.html"
    tree = snap.captures["desktop"].tree
    h1 = next(n for n in tree.nodes if n.tag == "h1")
    assert h1.text == "업로드한 사이트" and h1.styles["color"] == "rgb(10, 20, 30)"
    lead = next(n for n in tree.nodes if "lead" in n.attrs.get("class", ""))
    assert lead.styles["letter-spacing"] == "2px"  # 루트 기준 경로도 사이트 폴더 안에서 찾음
    logo = next(n for n in tree.nodes if n.attrs.get("alt") == "logo")
    assert logo.bbox.w > 0  # 이미지가 zip에서 실제로 불려 옴


def test_missing_files_recorded(captured):
    site, _ = captured
    assert "/mysite/js/missing.js" in site.missing


@pytest.fixture
def internal_server():
    """내부망 서버 흉내. 받은 요청 경로를 기록한다."""
    import http.server
    import threading

    hits: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            hits.append(self.path)
            self.send_response(200)
            self.send_header("content-type", "text/html")
            self.end_headers()
            self.wfile.write(b"<p>internal</p>")

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}", hits
    srv.shutdown()


def test_redirect_to_internal_is_blocked_not_captured(_browser, internal_server):
    """업로드한 HTML이 내부 주소로 이동하려 하면 요청이 나가지 않고, 오류 페이지를 결과로 저장하지도 않는다.

    (이미지·CSS·fetch 같은 하위 요청은 https 가짜 주소에서 http 내부 주소로 가는 것이라 Chromium이 먼저 막는다.
    메인 프레임 이동은 Chromium이 막지 않아 우리 가드가 막아야 한다.)
    """
    from worker.collector.snapshot import CollectError, capture_url

    internal, hits = internal_server
    site = read_zip(
        make_zip(
            {
                "index.html": f'<html><head><meta http-equiv="refresh" content="0;url={internal}/meta"></head><body>x</body></html>'
            }
        )
    )
    with pytest.raises(CollectError) as e:
        capture_url(site.entry_url, site=site, browser=_browser)
    assert e.value.code == "BLOCKED_ADDRESS"
    assert hits == []


def test_guard_is_what_blocks_it(_browser, internal_server):
    """위 테스트가 의미 있는지 확인: 가드를 끄면(allow_private) 실제로 내부 서버에 요청이 간다."""
    from worker.collector.snapshot import capture_url

    internal, hits = internal_server
    site = read_zip(
        make_zip(
            {
                "index.html": f'<html><head><meta http-equiv="refresh" content="0;url={internal}/meta"></head><body>x</body></html>'
            }
        )
    )
    capture_url(site.entry_url, site=site, browser=_browser, allow_private=True)
    assert set(hits) == {"/meta"}  # 뷰포트 두 개라 두 번


def test_rerender_uploaded_site(captured, _browser):
    from worker.collector.render import Renderer, style_diff

    site, snap = captured
    with Renderer(browser=_browser, site=site) as r:
        base = r.render(snap)
    assert style_diff(snap.captures["desktop"].tree, base["desktop"].tree) == {}
    assert base["desktop"].tree.page.final_url == snap.final_url


def _corrupt(data: bytes, marker: bytes) -> bytes:
    b = bytearray(data)
    i = b.find(marker) + len(marker) + 5
    for k in range(i, i + 20):
        b[k] ^= 0xFF
    return bytes(b)


def _encrypted_flag(data: bytes) -> bytes:
    b = bytearray(data)
    for sig, off in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        j = b.find(sig)
        b[j + off] |= 0x01
    return bytes(b)


@pytest.mark.parametrize(
    "data",
    [
        _corrupt(make_zip({"index.html": "<h1>" + "x" * 5000 + "</h1>"}), b"index.html"),
        _encrypted_flag(make_zip({"index.html": "<h1>a</h1>"})),
    ],
    ids=["corrupt", "encrypted"],
)
def test_broken_zip_is_400_not_500(data):
    """손상·암호 zip이 예외로 새어 나가 API 500이 되지 않게 INVALID_ZIP으로 바꾼다."""
    with pytest.raises(Exception) as e:
        read_zip(data)
    assert e.value.code == "INVALID_ZIP"


def test_case_insensitive_fallback():
    site = read_zip(make_zip({"index.html": "<p>", "Img/Logo.PNG": PNG_1PX}))
    assert site.resolve(f"{ORIGIN}/img/logo.png") == "Img/Logo.PNG"
    assert site.resolve(f"{ORIGIN}/Img/Logo.PNG") == "Img/Logo.PNG"  # 정확히 맞으면 그대로
