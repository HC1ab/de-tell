import pytest


@pytest.fixture(scope="module")
def _browser():
    """루트 conftest의 세션 범위 브라우저를 모듈 범위로 줄인다 (tests/signals/conftest.py와 같은 이유).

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
