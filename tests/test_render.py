"""패치 적용·재렌더 (#22). 고정 픽스처를 한 번 수집해 두고 여러 번 다시 렌더한다."""

from pathlib import Path

import pytest

pytest.importorskip("playwright")

from worker.collector.render import Renderer, prepare_html, style_diff  # noqa: E402
from worker.collector.snapshot import capture_url  # noqa: E402
from worker.contracts.tokens import CssPatch  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "collector"


@pytest.fixture(scope="module")
def snap(_browser):
    # 같은 스레드에서 Playwright를 두 번 시작할 수 없어 conftest의 공용 브라우저를 쓴다
    return capture_url((FIXTURES / "landing.html").resolve().as_uri(), allow_private=True, browser=_browser)


@pytest.fixture(scope="module")
def renderer(_browser):
    with Renderer(allow_private=True, browser=_browser) as r:
        yield r


@pytest.fixture(scope="module")
def baseline(snap, renderer):
    return renderer.render(snap)


def _by_class(tree, cls):
    return [n for n in tree.nodes if cls in n.attrs.get("class", "").split()]


def test_prepare_html():
    out = prepare_html(
        "<html><head><title>t</title></head><body><noscript><p>JS 켜 주세요</p></noscript>A</body></html>",
        "https://ex.com/a/",
    )
    assert "noscript" not in out and "JS 켜 주세요" not in out
    assert '<head><base href="https://ex.com/a/">' in out
    # 이미 base가 있으면 건드리지 않는다
    kept = prepare_html('<html><head><base href="/x/"></head></html>', "https://ex.com/")
    assert kept.count("<base") == 1


def test_baseline_reproduces_original(snap, baseline):
    """패치 없이 다시 렌더하면 원본 수집과 같아야 한다 (FR-20: 패치를 빼면 원본으로 돌아온다)."""
    for name in ("desktop", "mobile"):
        orig, base = snap.captures[name].tree, baseline[name].tree
        assert [n.selector for n in orig.nodes] == [n.selector for n in base.nodes]
        assert [n.text for n in orig.nodes] == [n.text for n in base.nodes]
        assert style_diff(orig, base) == {}
        assert [n.bbox for n in orig.nodes] == [n.bbox for n in base.nodes]
    # 스크롤 등장 효과가 끝난 상태(.in)가 그대로 유지된다 (스크립트를 다시 돌리지 않음)
    assert _by_class(baseline["desktop"].tree, "reveal")[0].styles["opacity"] == "1"


def test_patch_changes_only_targeted_styles(snap, baseline, renderer):
    patch = CssPatch(css=".card { border-radius: 4px; box-shadow: none; } h1 { color: rgb(17, 34, 51); }")
    patched = renderer.render(snap, patch)
    d = style_diff(baseline["desktop"].tree, patched["desktop"].tree)
    h1 = next(n for n in patched["desktop"].tree.nodes if n.tag == "h1")
    assert h1.styles["color"] == "rgb(17, 34, 51)"
    # color를 바꾸면 currentColor를 따르는 테두리색·글자 채움색도 같이 바뀌는 게 정상
    current_color = {"color", "-webkit-text-fill-color"} | {
        f"border-{s}-color" for s in ("top", "right", "bottom", "left")
    }
    assert "color" in d[h1.selector] and set(d[h1.selector]) <= current_color
    for card in _by_class(patched["desktop"].tree, "card"):
        assert card.styles["border-top-left-radius"] == "4px" and card.styles["box-shadow"] == "none"
    # 패치가 건드리지 않은 요소는 그대로, DOM·텍스트도 그대로
    changed_tags = {n.tag for n in patched["desktop"].tree.nodes if n.selector in d}
    assert changed_tags <= {"h1", "div", "span"}  # h1, 카드, h1 안의 강조 span(색 상속)
    assert [n.text for n in baseline["desktop"].tree.nodes] == [n.text for n in patched["desktop"].tree.nodes]
    assert patched["mobile"].tree.page.viewport.width == 390
    assert patched["desktop"].screenshot[:4] == b"\x89PNG"


def test_patch_beats_body_style_with_same_specificity(renderer, tmp_path):
    from worker.collector.schema import DESKTOP

    html = "<html><head></head><body><p class='x'>A</p><style>.x { color: rgb(255, 0, 0); }</style></body></html>"
    cap = renderer.render_html(html, None, DESKTOP, ".x { color: rgb(0, 0, 255); }")
    p = next(n for n in cap.tree.nodes if n.tag == "p")
    assert p.styles["color"] == "rgb(0, 0, 255)"


def test_scripts_do_not_run_and_noscript_hidden(renderer):
    from worker.collector.schema import DESKTOP

    html = "<html><head></head><body><div id='a'>A</div><noscript><div id='ns'>켜 주세요</div></noscript><script>document.body.append(document.createElement('section'))</script></body></html>"
    tree = renderer.render_html(html, None, DESKTOP).tree
    tags = [n.tag for n in tree.nodes]
    assert "section" not in tags  # 스크립트가 다시 돌지 않음
    assert tree.by_selector("#ns") is None  # noscript 제거


@pytest.fixture
def http_site(tmp_path):
    """tmp_path를 127.0.0.1의 임의 포트로 띄운다."""
    import functools
    import http.server
    import threading

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield tmp_path, f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def test_saved_html_served_at_original_url(renderer, http_site):
    """상대 경로 CSS가 원래 주소 기준으로 불리고, 서버의 현재 index.html이 아니라 저장한 HTML이 렌더된다."""
    from worker.collector.schema import DESKTOP

    root, base = http_site
    (root / "site.css").write_text("h2 { letter-spacing: 3px; }", encoding="utf-8")
    (root / "index.html").write_text("<h2>사이트가 그 사이 바뀜</h2>", encoding="utf-8")
    saved = (
        '<html><head><link rel="stylesheet" href="site.css"></head><body><h2>저장한 원본</h2></body></html>'
    )
    cap = renderer.render_html(saved, f"{base}/index.html", DESKTOP)
    h2 = next(n for n in cap.tree.nodes if n.tag == "h2")
    assert h2.text == "저장한 원본"
    assert h2.styles["letter-spacing"] == "3px"
    assert cap.tree.page.final_url == f"{base}/index.html"


def test_meta_refresh_removed():
    html = (
        '<html><head><meta http-equiv="refresh" content="0;url=https://evil.example/">'
        "<META HTTP-EQUIV=Refresh CONTENT=5></head><body>A</body></html>"
    )
    out = prepare_html(html, None)
    assert "refresh" not in out.lower() and "<body>A</body>" in out


def test_each_viewport_uses_its_own_final_url(snap):
    """모바일만 다른 주소(m.)로 간 사이트: 뷰포트별로 실제 도착한 주소로 렌더한다."""
    from worker.collector.snapshot import Snapshot, ViewportCapture

    seen = {}

    class Spy(Renderer):
        def render_html(self, html, base_url, viewport, css="", inline=None):
            seen[viewport.name] = base_url

    mobile = snap.captures["mobile"]
    page = mobile.tree.page.model_copy(update={"final_url": "https://m.ex.com/"})
    mobile2 = ViewportCapture(
        viewport=mobile.viewport,
        html=mobile.html,
        tree=mobile.tree.model_copy(update={"page": page}),
        screenshot=b"",
    )
    desktop = snap.captures["desktop"]
    page_d = desktop.tree.page.model_copy(update={"final_url": "https://ex.com/"})
    desktop2 = ViewportCapture(
        viewport=desktop.viewport,
        html=desktop.html,
        tree=desktop.tree.model_copy(update={"page": page_d}),
        screenshot=b"",
    )
    s2 = Snapshot(
        url="u",
        final_url="https://ex.com/",
        status=200,
        elapsed_s=0,
        captures={"desktop": desktop2, "mobile": mobile2},
    )
    Spy(browser=object()).render(s2)
    assert seen == {"desktop": "https://ex.com/", "mobile": "https://m.ex.com/"}


def test_render_timeout_has_no_upload_hint():
    from worker.collector.render import RENDER_TIMEOUT, _ms

    with pytest.raises(Exception) as e:
        _ms(0)
    assert e.value.code == RENDER_TIMEOUT and e.value.hint is None
