"""프로젝트·작업 API. 큐는 fakeredis 동기 실행, DB는 테스트 전용 DB, 저장소는 메모리로 바꿔 끼운다."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from fakeredis import FakeStrictRedis
from fastapi.testclient import TestClient
from rq import Queue

from api import deps
from api.main import app
from common import storage
from common.db import models as m
from worker import tasks
from worker.collector.schema import DESKTOP, MOBILE, BBox, PageInfo, StyleNode, StyleTree
from worker.collector.snapshot import CollectError, Snapshot, ViewportCapture

PNG = b"\x89PNG\r\n\x1a\nfake"


def _capture(vp) -> ViewportCapture:
    page = PageInfo(
        url="https://example.com", final_url="https://example.com/", title="t", lang="ko", viewport=vp,
        doc_width=vp.width, doc_height=900, root_vars={}, fonts=[], stylesheets=[],
    )  # fmt: skip
    node = StyleNode(
        id=0, parent=None, depth=0, tag="html", selector="html", bbox=BBox(x=0, y=0, w=1, h=1), visible=True
    )
    return ViewportCapture(
        viewport=vp, html="<html></html>", tree=StyleTree(page=page, nodes=[node]), screenshot=PNG
    )


def _fake_capture(url, **_):
    return Snapshot(
        url=url, final_url=url + "/", status=200, elapsed_s=1.2,
        captures={"desktop": _capture(DESKTOP), "mobile": _capture(MOBILE)},
    )  # fmt: skip


@pytest.fixture
def client(db, monkeypatch):
    redis = FakeStrictRedis()
    store: dict[str, bytes] = {}

    @contextmanager
    def same_session():  # 워커도 테스트 트랜잭션 안의 같은 세션을 쓴다
        yield db
        db.flush()

    monkeypatch.setattr(tasks, "session_scope", same_session)
    monkeypatch.setattr(tasks, "capture_url", _fake_capture)
    monkeypatch.setattr(storage, "put_object", lambda key, data, ctype: store.setdefault(key, data) and key)
    monkeypatch.setattr(storage, "get_object", lambda key: store[key])

    app.dependency_overrides[deps.get_db] = lambda: db
    app.dependency_overrides[deps.get_redis] = lambda: redis
    app.dependency_overrides[deps.get_queues] = lambda: (
        lambda name: Queue(name, connection=redis, is_async=False)
    )
    with TestClient(app) as c:
        c.store = store
        yield c
    app.dependency_overrides.clear()


def test_create_project_runs_collect_job(client):
    r = client.post("/api/projects", json={"url": "https://example.com"})
    assert r.status_code == 202, r.text
    body = r.json()
    pid, job = body["project"]["id"], body["job"]
    assert body["project"]["source_type"] == "url"
    assert job["url"] == f"/api/jobs/{job['id']}"

    j = client.get(job["url"]).json()
    assert j["status"] == "finished" and j["queue"] == "collect"
    assert j["progress"] == {"step": "완료", "percent": 100}
    assert set(j["result"]["snapshot_ids"]) == {"desktop", "mobile"}

    p = client.get(f"/api/projects/{pid}").json()
    assert [s["viewport"] for s in p["snapshots"]] == ["desktop", "mobile"]
    assert p["snapshots"][0]["final_url"] == "https://example.com/"
    assert f"originals/{pid}/desktop/screenshot.png" in client.store

    shot = client.get(p["snapshots"][0]["files"]["screenshot"])
    assert shot.status_code == 200 and shot.headers["content-type"] == "image/png" and shot.content == PNG
    styles = client.get(p["snapshots"][0]["files"]["styles"]).json()
    assert styles["schema_version"] == 1


def test_collect_failure_reports_user_error(client, monkeypatch):
    def fail(url, **_):
        raise CollectError("TIMEOUT", "제한 시간 안에 페이지를 수집하지 못했습니다.")

    monkeypatch.setattr(tasks, "capture_url", fail)
    r = client.post("/api/projects", json={"url": "https://example.com"})
    assert r.status_code == 202
    j = client.get(r.json()["job"]["url"]).json()
    assert j["status"] == "failed"
    assert j["error"]["code"] == "TIMEOUT"
    assert "zip" in j["error"]["hint"]  # FR-01: 실패 시 HTML 업로드 안내


@pytest.mark.parametrize(
    ("url", "code"),
    [("http://127.0.0.1:8000", "BLOCKED_ADDRESS"), ("ftp://example.com", "INVALID_URL")],
)
def test_bad_url_rejected_before_queue(client, url, code):
    r = client.post("/api/projects", json={"url": url})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == code


def test_error_format(client):
    r = client.post("/api/projects", json={})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = client.get("/api/projects/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404 and r.json()["error"] == {
        "code": "NOT_FOUND",
        "message": "프로젝트을(를) 찾을 수 없습니다.",
        "hint": None,
    }
    assert client.get("/api/jobs/nope").json()["error"]["code"] == "NOT_FOUND"
    assert client.get("/api/nothing-here").json()["error"]["code"] == "NOT_FOUND"


def test_expired_original_returns_410(client, db):
    p = m.Project(source_type="url", source_url="https://example.com")
    db.add(p)
    db.flush()
    s = m.Snapshot(
        project_id=p.id, viewport="desktop", dom_path="x", styles_path="y", screenshot_path="z",
        expires_at=datetime.now(UTC) - timedelta(minutes=1),
    )  # fmt: skip
    db.add(s)
    db.flush()
    r = client.get(f"/api/snapshots/{s.id}/screenshot")
    assert r.status_code == 410 and r.json()["error"]["code"] == "EXPIRED"


def test_openapi_published(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/api/projects", "/api/projects/{project_id}", "/api/jobs/{job_id}"} <= set(paths)


def test_cors_allows_frontend(client):
    r = client.options(
        "/api/projects",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST"},
    )
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"


# ───────────────────────── zip 업로드 (#9) ─────────────────────────


def _zip(files: dict[str, str]) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_upload_zip_runs_collect_job(client):
    data = _zip({"site/index.html": "<h1>업로드</h1>", "site/a.css": "h1{}"})
    r = client.post("/api/projects/upload", files={"file": ("site.zip", data, "application/zip")})
    assert r.status_code == 202, r.text
    body = r.json()
    pid = body["project"]["id"]
    assert body["project"]["source_type"] == "zip" and body["entry"] == "site/index.html"
    assert client.store[f"originals/{pid}/upload.zip"] == data

    j = client.get(body["job"]["url"]).json()
    assert j["status"] == "finished"
    assert j["result"]["entry"] == "site/index.html"
    p = client.get(f"/api/projects/{pid}").json()
    assert [s["viewport"] for s in p["snapshots"]] == ["desktop", "mobile"]


@pytest.mark.parametrize(
    ("data", "code"),
    [(b"not a zip", "INVALID_ZIP"), (None, "UNSAFE_PATH"), (None, "NO_HTML")],
)
def test_upload_rejects_bad_zip_before_queue(client, data, code):
    if code == "UNSAFE_PATH":
        data = _zip({"../evil.html": "<p>"})
    elif code == "NO_HTML":
        data = _zip({"a.css": "a{}"})
    r = client.post("/api/projects/upload", files={"file": ("x.zip", data, "application/zip")})
    assert r.status_code == 400 and r.json()["error"]["code"] == code
    assert client.store == {}
