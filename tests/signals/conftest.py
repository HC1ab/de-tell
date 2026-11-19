import pytest

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, load_config, registry


@pytest.fixture(scope="module")
def _browser():
    """루트 conftest의 세션 범위 브라우저를 모듈 범위로 줄인다.

    세션 내내 sync_playwright가 열려 있으면 뒤이어 도는 tests/test_collector.py가
    자기 sync_playwright를 못 연다 ('Sync API inside the asyncio loop').
    """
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
def run_signal(tree_from_html):
    """run_signal("S09", html) → SignalResult. params는 config/signals.yaml 값."""

    def run(signal_id: str, html: str, **kw) -> SignalResult:
        tree = tree_from_html(html, **kw)
        params = load_config()["signals"][signal_id].get("params") or {}
        return registry()[signal_id](CheckContext(tree=tree, params=params))

    return run
