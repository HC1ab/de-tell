"""공통 픽스처.

신호 검사기 테스트 예시:

    def test_s02_text_gradient(tree_from_html):
        tree = tree_from_html('<h1 style="background:linear-gradient(red,blue);-webkit-background-clip:text">A</h1>')
        r = diagnose_one("S02", tree)
        assert r.strength >= 0.5
"""

from __future__ import annotations

import pytest

from worker.collector.schema import DESKTOP, MOBILE, StyleTree, Viewport


@pytest.fixture(scope="session")
def _browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:
            if "Executable doesn't exist" in str(exc):
                pytest.skip("Chromium 미설치: python -m playwright install chromium")
            raise
        yield browser
        browser.close()


@pytest.fixture
def tree_from_html(_browser):
    """HTML 문자열을 실제 Chromium으로 렌더해 스타일 트리를 만든다. mobile=True면 390px."""
    from worker.collector.snapshot import extract_tree

    def make(html: str, *, mobile: bool = False) -> StyleTree:
        vp: Viewport = MOBILE if mobile else DESKTOP
        ctx = _browser.new_context(
            viewport={"width": vp.width, "height": vp.height}, device_scale_factor=1, is_mobile=vp.is_mobile
        )
        try:
            page = ctx.new_page()
            if "<html" not in html.lower():
                html = f'<!doctype html><html lang="ko"><head><meta name="viewport" content="width=device-width"></head><body>{html}</body></html>'
            page.set_content(html, wait_until="load")
            return extract_tree(page, vp, "about:test")
        finally:
            ctx.close()

    return make
