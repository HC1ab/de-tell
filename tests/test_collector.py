from pathlib import Path

import pytest

pytest.importorskip("playwright")

from worker.collector.schema import DESKTOP, MOBILE, StyleTree  # noqa: E402
from worker.collector.snapshot import CollectError, capture_url, validate_url  # noqa: E402

FIXTURE = (Path(__file__).parent / "fixtures" / "collector" / "landing.html").resolve().as_uri()


# ───────────────────────── 주소 검사 (브라우저 불필요) ─────────────────────────


@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1/", "http://localhost:8000/", "http://10.0.0.5/", "http://192.168.0.1/", "http://[::1]/",
     "http://169.254.169.254/latest/meta-data/", "http://100.64.0.1/"],
)  # fmt: skip
def test_private_addresses_blocked(url):
    with pytest.raises(CollectError) as e:
        validate_url(url)
    assert e.value.code == "BLOCKED_ADDRESS"


@pytest.mark.parametrize(
    "url", ["ftp://example.com/", "file:///etc/passwd", "javascript:alert(1)", "example.com"]
)
def test_invalid_scheme(url):
    with pytest.raises(CollectError) as e:
        validate_url(url)
    assert e.value.code == "INVALID_URL"


def test_public_ip_allowed():
    assert validate_url(" http://8.8.8.8/ ") == "http://8.8.8.8/"


def test_upload_hint_only_for_recoverable_errors():
    assert CollectError("TIMEOUT", "x").hint
    assert CollectError("BLOCKED_ADDRESS", "x").hint is None


# ───────────────────────── 실제 수집 (Chromium) ─────────────────────────


@pytest.fixture(scope="module")
def snap(_browser):
    return capture_url(FIXTURE, allow_private=True, timeout_s=60, browser=_browser)


def _one(tree: StyleTree, tag: str, cls: str | None = None):
    found = [
        n for n in tree.nodes if n.tag == tag and (cls is None or cls in n.attrs.get("class", "").split())
    ]
    assert found, f"{tag}.{cls} 없음"
    return found[0]


def test_both_viewports(snap):
    assert set(snap.captures) == {"desktop", "mobile"}
    assert snap.captures["desktop"].tree.page.viewport.width == DESKTOP.width
    assert snap.captures["mobile"].tree.page.viewport.width == MOBILE.width
    for cap in snap.captures.values():
        assert cap.screenshot[:8] == b"\x89PNG\r\n\x1a\n"
        assert "<h1>" in cap.html
    assert snap.elapsed_s < 60


def test_selectors_unique(snap):
    for cap in snap.captures.values():
        sels = [n.selector for n in cap.tree.nodes]
        assert len(sels) == len(set(sels))
        assert cap.tree.nodes[0].tag == "html" and cap.tree.nodes[0].parent is None
        # id가 하나뿐인 요소는 #id로 짧게
        assert cap.tree.by_selector("#features") is not None


def test_styles_and_text(snap):
    tree = snap.captures["desktop"].tree
    h1 = _one(tree, "h1")
    assert h1.text == "당신의 비즈니스를"
    assert h1.styles["text-align"] == "center"
    assert h1.styles["font-family"].startswith("Inter")
    accent = _one(tree, "span", "accent")
    assert accent.text == "혁신적으로"
    assert "linear-gradient" in accent.styles["background-image"]
    assert accent.styles["background-clip"] == "text"
    badge = _one(tree, "span", "badge")
    assert badge.styles["border-top-left-radius"] == "9999px"


def test_cards_layout_per_viewport(snap):
    def cards(name):
        t = snap.captures[name].tree
        return [n for n in t.nodes if "card" in n.attrs.get("class", "").split()]

    d, m = cards("desktop"), cards("mobile")
    assert len(d) == len(m) == 3
    assert len({c.bbox.y for c in d}) == 1 and len({c.bbox.x for c in d}) == 3  # 가로 3열
    assert len({c.bbox.x for c in m}) == 1 and len({c.bbox.y for c in m}) == 3  # 세로로 쌓임
    assert "rgba(99, 102, 241" in d[0].styles["box-shadow"]
    assert d[0].pseudo["before"]["width"] == "3px"
    svg = [n for n in snap.captures["desktop"].tree.nodes if n.tag == "svg"][0]
    assert svg.styles["stroke"] == "rgb(129, 140, 248)"


def test_hidden_and_reveal(snap):
    tree = snap.captures["desktop"].tree
    hidden = _one(tree, "div", "hidden")
    assert hidden.visible is False and hidden.styles == {"display": "none"}
    reveal = _one(tree, "section", "reveal")
    assert reveal.styles["opacity"] == "1"  # 스크롤로 등장 효과가 끝난 상태
    assert reveal.attrs["data-aos"] == "fade-up"
    assert reveal.bbox.y > 2000  # 문서 기준 좌표


def test_page_info(snap):
    page = snap.captures["desktop"].tree.page
    assert page.title == "테스트 랜딩" and page.lang == "ko"
    assert page.root_vars["--radius"] == "0.5rem"
    assert page.doc_height > 2000
    assert page.stylesheets and page.stylesheets[0].readable


def test_save(snap, tmp_path):
    out = snap.save(tmp_path / "s")
    for name in ("desktop", "mobile"):
        for f in ("page.html", "styles.json", "screenshot.png"):
            assert (out / name / f).stat().st_size > 0
    tree = StyleTree.model_validate_json((out / "desktop" / "styles.json").read_text(encoding="utf-8"))
    assert tree.schema_version == 1
    assert (out / "meta.json").exists()


def test_timeout(_browser):
    with pytest.raises(CollectError) as e:
        capture_url(FIXTURE, allow_private=True, timeout_s=0.001, browser=_browser)
    assert e.value.code == "TIMEOUT"
    assert e.value.hint


# ───────────────────────── 리다이렉트·DNS로 내부 주소에 닿는 경우 ─────────────────────────


@pytest.fixture
def local_site():
    """127.0.0.1에서 /a(→/b로 302)와 /b를 내려 주는 서버."""
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/a":
                self.send_response(302)
                self.send_header("Location", "/b")
                self.end_headers()
            else:
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write("<h1>내부 서비스 응답</h1>".encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_port
    srv.shutdown()


@pytest.mark.parametrize("path", ["/a", "/b"])
def test_response_from_private_address_is_blocked(_browser, monkeypatch, local_site, path):
    """주소 검사(route 핸들러)는 통과했는데 실제로 접속한 서버가 내부 주소면 수집을 멈춘다.
    리다이렉트는 route 핸들러를 거치지 않고, DNS 답은 검사 뒤에 바뀔 수 있다."""
    import worker.collector.snapshot as snap_mod

    monkeypatch.setattr(snap_mod, "validate_url", lambda url, **kw: url)
    monkeypatch.setattr(snap_mod._PublicOnlyGuard, "__call__", lambda self, route: route.continue_())
    with pytest.raises(CollectError) as e:
        capture_url(
            f"http://127.0.0.1:{local_site}{path}", timeout_s=30, browser=_browser, viewports=(DESKTOP,)
        )
    assert e.value.code == "BLOCKED_ADDRESS"
