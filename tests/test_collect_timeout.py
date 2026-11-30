"""수집 제한 시간 보장 (#113). 제한을 넘기면 TIMEOUT_GRACE_S 안에 반드시 성공이나 TIMEOUT으로 끝난다."""

import http.server
import threading
import time

import pytest

from worker.collector.snapshot import TIMEOUT_GRACE_S, CollectError, capture_url, extract_tree


@pytest.fixture
def slow_site():
    """'/'는 바로 응답하지만 그 안의 이미지는 15초 동안 응답하지 않는다 → load 이벤트가 오지 않는 사이트."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            if self.path.startswith("/slow"):
                time.sleep(15)  # load 대기(10초)보다 길게
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.end_headers()
            if not self.path.startswith("/slow"):
                body = '<!doctype html><html><head><meta name="viewport" content="width=device-width"></head><body><h1>느린 사이트</h1><img src="/slow.png"></body></html>'
                self.wfile.write(body.encode())

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/"
    srv.shutdown()


def test_page_without_load_event_is_still_captured(_browser, slow_site):
    """load가 오지 않는 사이트(#113 de01)도 문서가 준비되면 수집한다."""
    start = time.monotonic()
    snap = capture_url(slow_site, allow_private=True, timeout_s=40, browser=_browser)
    took = time.monotonic() - start
    h1 = next(n for n in snap.captures["desktop"].tree.nodes if n.tag == "h1")
    assert h1.text == "느린 사이트"
    assert took < 40  # load를 10초까지만 기다리고 넘어간다 (예전에는 load를 기다리다 TIMEOUT)
    assert set(snap.captures) == {"desktop", "mobile"}  # 데스크톱이 시간을 다 써서 모바일이 실패하지 않는다


def test_time_limit_is_kept(_browser, slow_site):
    """제한이 짧아도 제한 + 여유 안에 TIMEOUT으로 끝난다 (예전엔 101초까지 늘어짐)."""
    limit = 4
    start = time.monotonic()
    with pytest.raises(CollectError) as e:
        capture_url(slow_site, allow_private=True, timeout_s=limit, browser=_browser)
    took = time.monotonic() - start
    assert e.value.code == "TIMEOUT" and e.value.hint  # zip 안내
    assert took < limit + TIMEOUT_GRACE_S, took


def test_extract_stops_at_budget(_browser):
    """요소가 아주 많은 페이지: 트리 추출이 남은 시간을 넘기면 멈춘다."""
    from worker.collector.schema import DESKTOP

    ctx = _browser.new_context()
    try:
        page = ctx.new_page()
        page.set_content("<body>" + "<div><span>x</span></div>" * 20000 + "</body>")
        start = time.monotonic()
        with pytest.raises(CollectError) as e:
            extract_tree(page, DESKTOP, "about:test", budget_ms=50)
        assert e.value.code == "TIMEOUT"
        assert time.monotonic() - start < 2
        assert len(extract_tree(page, DESKTOP, "about:test").nodes) > 40000  # 시간이 충분하면 끝까지
    finally:
        ctx.close()


def test_rq_job_timeout_reports_zip_hint(monkeypatch):
    """워커가 밀려 작업 제한에 먼저 걸려도 화면에는 INTERNAL 대신 TIMEOUT·zip 안내가 나간다."""
    from rq.timeouts import JobTimeoutException

    from worker import tasks

    reported = {}

    def boom(**kw):
        raise JobTimeoutException("Task exceeded maximum timeout value (120 seconds)")

    monkeypatch.setattr(tasks, "capture_url", boom)
    monkeypatch.setattr(tasks, "report_progress", lambda *a: None)
    monkeypatch.setattr(
        tasks, "report_error", lambda code, message, hint=None: reported.update(code=code, hint=hint)
    )
    with pytest.raises(JobTimeoutException):
        tasks._capture(url="https://example.com")
    assert reported["code"] == "TIMEOUT" and "zip" in reported["hint"]
