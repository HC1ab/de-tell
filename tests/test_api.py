"""프로젝트·작업 API. 큐는 fakeredis 동기 실행, DB는 테스트 전용 DB, 저장소는 메모리로 바꿔 끼운다."""

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from fakeredis import FakeStrictRedis
from fastapi.testclient import TestClient
from rq import Queue
from sqlalchemy import select

from api import deps
from api.main import app
from common import storage
from common.db import models as m
from worker import tasks
from worker.collector.schema import DESKTOP, MOBILE, BBox, PageInfo, StyleNode, StyleTree
from worker.collector.snapshot import CollectError, Snapshot, ViewportCapture
from worker.contracts.diagnosis import SignalResult
from worker.signals import base as signals_base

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
    assert {
        "/api/projects",
        "/api/projects/{project_id}",
        "/api/jobs/{job_id}",
        "/api/projects/{project_id}/diagnose",
        "/api/projects/{project_id}/diagnosis",
    } <= set(paths)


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


# ───────────────────────── 3안 생성 (#35) ─────────────────────────


def _fake_pipeline_result(snapshot):
    from worker.contracts.diagnosis import Diagnosis, PatternLevel
    from worker.contracts.guards import GuardKind, GuardResult
    from worker.contracts.tokens import (
        Cause,
        CauseType,
        Change,
        CssPatch,
        Suggestion,
        SuggestionKind,
        TokenPlan,
        TokenSet,
        Variant,
    )
    from worker.pipeline import PipelineResult, VariantResult

    variants = []
    for i, label in enumerate(("conservative", "balanced", "bold")):
        v = Variant(label=label, probability=0.3, tokens={}, causes={})
        patch = CssPatch(
            css=f"h1{{color:#00000{i}}}",
            changes=[
                Change(
                    cause=Cause(type=CauseType.SIGNAL, id="S01"),
                    selector="h1",
                    property="color",
                    before="#6366f1",
                    after=f"#00000{i}",
                )
            ],
            suggestions=[  # 제안은 1안에만 (#38)
                Suggestion(
                    signal="S17",
                    kind=SuggestionKind.COPY,
                    selector="h2",
                    text="가장 안전하고 빠르게",
                    match="가장 안전하고 빠르게",
                    message="구체적인 사실로 바꿔 보세요",
                )
            ]
            if i == 0
            else [],
        )
        preserved = label != "bold"  # 과감 안은 보존 검증 실패 → 숨김
        variants.append(
            VariantResult(
                variant=v,
                patch=patch,
                tokens=TokenSet(tokens={}),
                guards=[
                    GuardResult(
                        kind=GuardKind.PRESERVATION,
                        passed=preserved,
                        reasons=[] if preserved else ["섹션 2 IoU 0.7"],
                    ),
                    GuardResult(kind=GuardKind.REGATE, passed=True),
                ],
                captures={
                    n: ViewportCapture(viewport=c.viewport, html=c.html, tree=c.tree, screenshot=PNG)
                    for n, c in snapshot.captures.items()
                },
                fix_rounds=1,
                diagnosis_after=Diagnosis(
                    total_score=12.5 - i,
                    removable_score=0,
                    pattern_count=1,
                    pattern_level=PatternLevel.LOW,
                    signals=[],
                )
                if preserved
                else None,
            )  # fmt: skip
        )
    diag = Diagnosis(
        total_score=40, removable_score=30, pattern_count=3, pattern_level=PatternLevel.MEDIUM, signals=[]
    )
    plan = TokenPlan(
        variants=[v.variant for v in variants], prompt_version="token_plan.v1", model_version="fake-model"
    )
    return PipelineResult(
        variants=variants, diagnosis=diag, plan=plan, plan_rounds=1, timed_out=False, timings={"total": 1.0}
    )


@pytest.fixture
def restyle_fakes(monkeypatch):
    from worker import pipeline
    from worker.collector import render

    class NoBrowser:
        def __init__(self, **kw):
            self.site = kw.get("site")

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    seen = {}

    def fake_restyle(snapshot, selection, *, renderer, dna=None, progress=None, **kw):
        seen["selection"], seen["snapshot"] = selection, snapshot
        return _fake_pipeline_result(snapshot)

    monkeypatch.setattr(render, "Renderer", NoBrowser)
    monkeypatch.setattr(pipeline, "restyle", fake_restyle)
    return seen


def test_restyle_flow(client, restyle_fakes):
    pid = client.post("/api/projects", json={"url": "https://example.com"}).json()["project"]["id"]

    body = {"locks": {"colors": ["#ff0000"]}, "mood": "warm", "preset": "local_shop"}
    r = client.post(f"/api/projects/{pid}/restyles", json=body)
    assert r.status_code == 202, r.text
    sel_id, job = r.json()["selection_id"], r.json()["job"]

    j = client.get(job["url"]).json()
    assert j["status"] == "finished" and j["queue"] == "restyle", j
    assert j["result"]["visible"] == 2 and len(j["result"]["restyle_ids"]) == 3
    # 저장한 원본을 다시 불러와 파이프라인에 넘겼다
    assert restyle_fakes["selection"].locks.colors == ["#ff0000"]
    assert set(restyle_fakes["snapshot"].captures) == {"desktop", "mobile"}

    listed = client.get(f"/api/selections/{sel_id}/restyles").json()["restyles"]
    assert [x["label"] for x in listed] == ["conservative", "balanced"]  # 보존 검증 실패 안은 숨김
    everything = client.get(f"/api/selections/{sel_id}/restyles?include_hidden=true").json()["restyles"]
    bold = everything[2]
    assert bold["visible"] is False and bold["guards"][0]["reasons"] == ["섹션 2 IoU 0.7"]
    assert [x["score_after"] for x in everything] == [12.5, 11.5, None]  # 수정 후 점수 (#92-5)

    first = listed[0]
    assert first["changes"] == [
        {
            "cause_type": "signal",
            "cause_id": "S01",
            "selector": "h1",
            "property": "color",
            "before": "#6366f1",
            "after": "#000000",
        }
    ]
    assert first["model_version"] == "fake-model"
    # 고치지 않고 제안만 하는 것 (#38): 워커가 저장한 suggestions.json을 그대로 돌려준다
    assert [(x["signal"], x["kind"], x["text"]) for x in first["suggestions"]] == [
        ("S17", "copy", "가장 안전하고 빠르게")
    ]
    assert listed[1]["suggestions"] == []  # 제안이 없던 안은 파일도 없다
    css = client.get(first["files"]["patch"])
    assert (
        css.status_code == 200
        and css.text == "h1{color:#000000}"
        and css.headers["content-type"].startswith("text/css")
    )
    assert client.get(first["files"]["desktop"]).content == PNG
    assert client.get(f"/api/restyles/{first['id']}").json()["variant"] == 1


def test_restyle_rejects_bad_requests(client, restyle_fakes, db):
    pid = client.post("/api/projects", json={"url": "https://example.com"}).json()["project"]["id"]
    # 10.2절 규칙: 세 속성 모두면 강도 상한 60%
    r = client.post(
        f"/api/projects/{pid}/restyles",
        json={"reference_attrs": ["color", "font", "shape"], "reference_strength": 90},
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert (
        client.post("/api/projects/00000000-0000-0000-0000-000000000000/restyles", json={}).status_code == 404
    )

    # 수집이 안 끝난 프로젝트
    p = m.Project(source_type="url", source_url="https://example.com")
    db.add(p)
    db.flush()
    r = client.post(f"/api/projects/{p.id}/restyles", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_COLLECTED"

    # 원본이 지워진 프로젝트
    p.originals_purged_at = datetime.now(UTC)
    db.flush()
    assert client.post(f"/api/projects/{p.id}/restyles", json={}).json()["error"]["code"] == "EXPIRED"


def test_export_bundle(client, restyle_fakes, db):
    import io
    import zipfile

    pid = client.post("/api/projects", json={"url": "https://example.com"}).json()["project"]["id"]
    sel = client.post(f"/api/projects/{pid}/restyles", json={}).json()["selection_id"]
    rid = client.get(f"/api/selections/{sel}/restyles").json()["restyles"][0]["id"]

    r = client.get(f"/api/restyles/{rid}/export")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert 'filename="detell-1-conservative.zip"' in r.headers["content-disposition"]
    names = set(zipfile.ZipFile(io.BytesIO(r.content)).namelist())
    assert names == {"detell-patch.css", "tokens.json", "preview.html", "README.md", "SKILL.md", "DESIGN.md"}
    assert len(db.scalars(select(m.Export)).all()) == 1

    again = client.get(f"/api/restyles/{rid}/export")  # 두 번째는 저장해 둔 묶음을 그대로
    assert again.content == r.content and len(db.scalars(select(m.Export)).all()) == 1


def test_restyle_reference_dna_must_belong_to_project(client, restyle_fakes, db):
    from worker.contracts.dna import DnaSource, StyleDna

    pid = client.post("/api/projects", json={"url": "https://example.com"}).json()["project"]["id"]
    other = m.Project(source_type="url", source_url="https://other.example")
    db.add(other)
    db.flush()
    foreign = m.StyleDnaRow(
        project_id=other.id, source_type="url", dna=StyleDna(source=DnaSource.URL, palette=[])
    )
    db.add(foreign)
    db.flush()
    for dna_id in ("not-a-uuid", str(foreign.id)):
        r = client.post(f"/api/projects/{pid}/restyles", json={"reference_dna_id": dna_id})
        assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND", r.text


def test_restyle_reference_recollects_and_returns_metrics(client, restyle_fakes, db, monkeypatch):
    """URL 참고: 참고 페이지를 다시 수집해 넘기고 그 시간만큼 제한을 줄인다. 참고 지표를 응답에 (#92-3·5)."""
    from worker import pipeline, tasks
    from worker.contracts.dna import DnaSource, StyleDna
    from worker.contracts.guards import GuardKind, GuardResult

    pid = client.post("/api/projects", json={"url": "https://example.com"}).json()["project"]["id"]
    dna = m.StyleDnaRow(
        project_id=uuid.UUID(pid), source_type="url", source_url="https://ref.example",
        dna=StyleDna(source=DnaSource.URL, palette=[]),
    )  # fmt: skip
    db.add(dna)
    db.flush()
    ref_snap = object()
    monkeypatch.setattr(tasks, "_recollect_reference", lambda url: (ref_snap, 30.0) if url else (None, 0))
    metrics = {"strength": 60, "stack": 1, "retention": 0.4, "reflection": 0.6, "different_axes": 3}
    seen = {}

    def fake_restyle(snapshot, selection, *, renderer, dna=None, progress=None, **kw):
        seen.update(kw)
        res = _fake_pipeline_result(snapshot)
        res.variants[0].guards.append(
            GuardResult(kind=GuardKind.REFERENCE, passed=True, details={"metrics": metrics})
        )
        return res

    monkeypatch.setattr(pipeline, "restyle", fake_restyle)
    body = {"reference_dna_id": str(dna.id), "reference_attrs": ["color"], "reference_strength": 90}
    r = client.post(f"/api/projects/{pid}/restyles", json=body)
    assert r.status_code == 202, r.text
    assert seen["reference_snapshot"] is ref_snap
    assert seen["time_limit_s"] == pipeline.TIME_LIMIT_S - 30.0
    listed = client.get(f"/api/selections/{r.json()['selection_id']}/restyles").json()["restyles"]
    assert listed[0]["reference"] == metrics and listed[1]["reference"] is None


@pytest.mark.parametrize(
    "exc, code",
    [
        (NotImplementedError, "NOT_READY"),  # LLM 설정 없음·stub 단계
        ("plan_error", "PLAN_FAILED"),  # 1회차 토큰 계획이 쓸 수 있는 안을 못 냄
    ],
)
def test_restyle_failure_is_reported(client, monkeypatch, exc, code):
    from worker import pipeline
    from worker.collector import render
    from worker.planner.plan import PlanError

    if exc == "plan_error":
        exc = PlanError

    class NoBrowser:
        def __init__(self, **kw): ...
        def __enter__(self):
            return self

        def __exit__(self, *a): ...

    def not_yet(*a, **k):
        raise exc

    monkeypatch.setattr(render, "Renderer", NoBrowser)
    monkeypatch.setattr(pipeline, "restyle", not_yet)
    pid = client.post("/api/projects", json={"url": "https://example.com"}).json()["project"]["id"]
    job = client.post(f"/api/projects/{pid}/restyles", json={}).json()["job"]
    j = client.get(job["url"]).json()
    assert j["status"] == "failed" and j["error"]["code"] == code


def test_result_files_gone_after_purge(client, restyle_fakes, db):
    pid = client.post("/api/projects", json={"url": "https://example.com"}).json()["project"]["id"]
    sel = client.post(f"/api/projects/{pid}/restyles", json={}).json()["selection_id"]
    first = client.get(f"/api/selections/{sel}/restyles").json()["restyles"][0]
    db.get(m.Project, uuid.UUID(pid)).originals_purged_at = datetime.now(UTC)
    db.flush()
    r = client.get(first["files"]["desktop"])
    assert r.status_code == 410 and r.json()["error"]["code"] == "EXPIRED"


def test_export_gone_after_purge(client, restyle_fakes, db):
    pid = client.post("/api/projects", json={"url": "https://example.com"}).json()["project"]["id"]
    sel = client.post(f"/api/projects/{pid}/restyles", json={}).json()["selection_id"]
    rid = client.get(f"/api/selections/{sel}/restyles").json()["restyles"][0]["id"]
    assert client.get(f"/api/restyles/{rid}/export").status_code == 200
    db.get(m.Project, uuid.UUID(pid)).originals_purged_at = datetime.now(UTC)
    db.flush()
    r = client.get(f"/api/restyles/{rid}/export")
    assert r.status_code == 410 and r.json()["error"]["code"] == "EXPIRED"


# ── 진단 (#13) ──


def _collected(client, monkeypatch, text=""):
    """텍스트 있는 html 노드 하나짜리 페이지를 수집하고, S17만 '텍스트 있는 노드'를 잡는 가짜 검사기로 바꾼다.
    실제 검사기 구현과 무관하게 API·작업·저장 흐름만 본다."""

    def capture(url, **_):
        snap = _fake_capture(url)
        for cap in snap.captures.values():
            cap.tree.nodes[0].text = text
        return snap

    def fake_s17(ctx):
        hits = [n.selector for n in ctx.nodes() if n.text]
        return SignalResult(strength=1 if hits else 0, selectors=hits)

    monkeypatch.setattr(tasks, "capture_url", capture)
    monkeypatch.setattr(signals_base, "registry", lambda: {"S17": fake_s17})
    return client.post("/api/projects", json={"url": "https://example.com"}).json()["project"]["id"]


def test_diagnose_then_get_diagnosis(client, monkeypatch):
    pid = _collected(client, monkeypatch, text="혁신적인 서비스로 업무를 손쉽게 바꾸세요.")
    r = client.post(f"/api/projects/{pid}/diagnose")
    assert r.status_code == 202, r.text
    j = client.get(r.json()["url"]).json()
    assert j["status"] == "finished" and j["queue"] == "diagnose"
    assert j["progress"]["percent"] == 100

    d = client.get(f"/api/projects/{pid}/diagnosis").json()
    assert d["id"] == j["result"]["diagnosis_id"]
    assert [s["id"] for s in d["signals"]] == [f"S{i:02d}" for i in range(1, 18)]
    assert all(s["fix"] for s in d["signals"])  # FR-05: 신호마다 수정 계획 한 줄
    s17 = next(s for s in d["signals"] if s["id"] == "S17")
    assert s17["strength"] == 1 and s17["target_count"] == 1 and s17["selectors"] == ["html"]
    assert d["total_score"] == 5 and d["removable_score"] == 0  # S17은 '제안만' 묶음
    assert d["pattern_count"] == 1 and d["pattern_level"] == "low"
    v = d["verdict"]  # 'AI 같다' 판정 (#110)
    assert v["nearest"] in {"gamma", "replit", "lovable", "designer"} and set(v["distances"]) >= {"designer"}
    assert v["looks_ai"] == (v["nearest"] != "designer") and j["result"]["looks_ai"] == v["looks_ai"]
    assert set(v["candidates"]) == {f"C{i:02d}" for i in range(1, 16)}
    assert len(v["evidence_names"]) == len(v["evidence"])


def test_diagnose_excludes_locked(client, monkeypatch):
    pid = _collected(client, monkeypatch, text="혁신적인 서비스입니다.")
    client.post(f"/api/projects/{pid}/diagnose", json={"locked": ["html"]})
    assert client.get(f"/api/projects/{pid}/diagnosis").json()["total_score"] == 0


def test_diagnose_requires_snapshot(client, db):
    p = m.Project(source_type="url", source_url="https://example.com")
    db.add(p)
    db.flush()
    r = client.post(f"/api/projects/{p.id}/diagnose")
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_COLLECTED"
    r = client.get(f"/api/projects/{p.id}/diagnosis")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_diagnose_unknown_project(client):
    r = client.post("/api/projects/00000000-0000-0000-0000-000000000000/diagnose")
    assert r.status_code == 404


def test_diagnose_after_originals_purged(client, monkeypatch, db):
    pid = _collected(client, monkeypatch)
    db.get(m.Project, uuid.UUID(pid)).originals_purged_at = datetime.now(UTC)
    db.flush()
    r = client.post(f"/api/projects/{pid}/diagnose")
    assert r.status_code == 410 and r.json()["error"]["code"] == "EXPIRED"


# ───────────────────────── 공유 링크 (#52) ─────────────────────────


@pytest.fixture
def shareable(client, restyle_fakes, monkeypatch):
    """수집 → 3안 생성까지 끝난 상태. 저장소 복사도 메모리에서."""

    def copy_object(src, dst):
        client.store[dst] = client.store[src]
        return dst

    def delete_prefix(prefix):
        for k in [k for k in client.store if k.startswith(prefix)]:
            del client.store[k]
        return 0

    monkeypatch.setattr(storage, "copy_object", copy_object)
    monkeypatch.setattr(storage, "delete_prefix", delete_prefix)
    pid = client.post("/api/projects", json={"url": "https://example.com"}).json()["project"]["id"]
    sel = client.post(f"/api/projects/{pid}/restyles", json={}).json()["selection_id"]
    everything = client.get(f"/api/selections/{sel}/restyles?include_hidden=true").json()["restyles"]
    return pid, everything


def test_share_requires_consent_and_exposes_only_screenshots(client, shareable):
    pid, restyles = shareable
    rid = restyles[0]["id"]
    r = client.post(f"/api/restyles/{rid}/shares", json={"consent": False})
    assert r.status_code == 400 and r.json()["error"]["code"] == "CONSENT_REQUIRED"

    r = client.post(f"/api/restyles/{rid}/shares", json={"consent": True})
    assert r.status_code == 201, r.text
    share = r.json()
    assert len(share["id"]) >= 22  # 추측할 수 없는 토큰
    assert set(share["images"]) == {"desktop", "mobile"}

    page = client.get(f"/api/shares/{share['id']}")
    assert page.status_code == 200 and page.headers["x-robots-tag"].startswith("noindex")
    body = page.json()
    # 원본 HTML·주소·프로젝트 ID는 공유 응답에 없다
    assert "example.com" not in page.text and pid not in page.text
    assert body["label"] == "conservative"
    img = client.get(body["images"]["desktop"]["after"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    assert client.get(f"/api/shares/{share['id']}/page.html").status_code == 404  # 정해진 이미지 말고는 없음


def test_share_survives_original_purge_but_expires_after_30_days(client, shareable, db):
    pid, restyles = shareable
    share = client.post(f"/api/restyles/{restyles[0]['id']}/shares", json={"consent": True}).json()

    # 원본·결과가 24시간 뒤 지워져도 공유 스크린샷은 shared/에 남는다
    db.get(m.Project, uuid.UUID(pid)).originals_purged_at = datetime.now(UTC)
    for k in [k for k in client.store if k.startswith(("originals/", "results/"))]:
        del client.store[k]
    db.flush()
    assert client.get(share["images"]["desktop"]["before"]).status_code == 200
    # 원본이 지워진 뒤에는 새 공유를 만들 수 없다
    assert client.post(f"/api/restyles/{restyles[1]['id']}/shares", json={"consent": True}).status_code == 410

    db.get(m.Share, share["id"]).expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.flush()
    r = client.get(f"/api/shares/{share['id']}")
    assert r.status_code == 410 and r.json()["error"]["code"] == "EXPIRED"


def test_hidden_variant_cannot_be_shared(client, shareable):
    _, restyles = shareable
    hidden = next(r for r in restyles if not r["visible"])  # 보존 검증 실패 안
    assert client.post(f"/api/restyles/{hidden['id']}/shares", json={"consent": True}).status_code == 404
    assert client.get("/api/shares/nope").status_code == 404


def test_restyle_exposes_signal_scores_before_after(client, monkeypatch):
    """#114: 3안 비교 화면이 쓰는 안별 신호 전후와 남은 신호."""
    from worker import pipeline
    from worker.collector import render
    from worker.contracts.diagnosis import Diagnosis, FixGroup, Grade, PatternLevel, SignalScore
    from worker.contracts.guards import GuardKind, GuardResult

    def sig(sid, strength):
        return SignalScore(
            id=sid,
            name=sid,
            area="color",
            grade=Grade.P0,
            weight=10,
            group=FixGroup.REMOVABLE,
            strength=strength,
            score=10 * strength,
        )

    def diag(*s):
        return Diagnosis(
            total_score=sum(x.score for x in s),
            removable_score=0,
            pattern_count=0,
            pattern_level=PatternLevel.LOW,
            signals=list(s),
        )

    class NoBrowser:
        def __init__(self, **kw): ...
        def __enter__(self):
            return self

        def __exit__(self, *a): ...

    def fake(snapshot, selection, **kw):
        res = _fake_pipeline_result(snapshot)
        res.diagnosis = diag(sig("S01", 1.0), sig("S09", 1.0))
        for v in res.variants:
            v.diagnosis_after = diag(sig("S01", 0.0), sig("S09", 1.0))
            v.guards[1] = GuardResult(
                kind=GuardKind.REGATE,
                passed=False,
                retry_signals=["S09"],
                reasons=["가운데 정렬 히어로가 남음"],
            )
        return res

    monkeypatch.setattr(render, "Renderer", NoBrowser)
    monkeypatch.setattr(pipeline, "restyle", fake)
    pid = client.post("/api/projects", json={"url": "https://example.com"}).json()["project"]["id"]
    sel = client.post(f"/api/projects/{pid}/restyles", json={}).json()["selection_id"]
    first = client.get(f"/api/selections/{sel}/restyles").json()["restyles"][0]
    by_id = {s["id"]: s for s in first["signals"]}
    assert (by_id["S01"]["score_before"], by_id["S01"]["score_after"]) == (10, 0)
    assert (by_id["S09"]["score_before"], by_id["S09"]["score_after"]) == (10, 10)
    assert first["score_after"] == 10
    assert first["remaining_signals"] == ["S09"]
    assert client.get(f"/api/restyles/{first['id']}").json()["signals"] == first["signals"]
