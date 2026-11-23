import pytest

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, load_config, registry

# 브라우저는 루트 conftest의 세션 범위 _browser를 그대로 쓴다.
# 수집기·렌더 테스트도 같은 브라우저를 넘겨받으므로(capture_url·Renderer의 browser=) Playwright가 두 번 시작되지 않는다.


@pytest.fixture
def run_signal(tree_from_html):
    """run_signal("S09", html) → SignalResult. params는 config/signals.yaml 값."""

    def run(signal_id: str, html: str, **kw) -> SignalResult:
        tree = tree_from_html(html, **kw)
        params = load_config()["signals"][signal_id].get("params") or {}
        return registry()[signal_id](CheckContext(tree=tree, params=params))

    return run
