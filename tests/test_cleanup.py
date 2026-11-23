"""원본 24시간 자동 삭제 (#21). 만료 시간을 지난 것처럼 만든 데이터로 실제 삭제를 확인한다."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from common import storage
from common.db import models as m
from worker import cleanup
from worker.contracts.diagnosis import PatternLevel

NOW = datetime(2026, 11, 21, 12, 0, tzinfo=UTC)


@pytest.fixture
def store(db, monkeypatch):
    files: dict[str, bytes] = {}

    @contextmanager
    def same_session():
        yield db
        db.flush()

    def delete_keys(keys):
        for k in keys:
            files.pop(k, None)
        return len(keys)

    def delete_prefix(prefix):
        return delete_keys([k for k in list(files) if k.startswith(prefix)])

    monkeypatch.setattr(cleanup, "session_scope", same_session)
    monkeypatch.setattr(storage, "delete_keys", delete_keys)
    monkeypatch.setattr(storage, "delete_prefix", delete_prefix)
    return files


def _project(
    db, store, *, age: timedelta, source_type="url", with_snapshot=True, snapshot_age: timedelta | None = None
):
    p = m.Project(source_type=source_type, source_url="https://example.com", created_at=NOW - age)
    db.add(p)
    db.flush()
    pid = str(p.id)
    if source_type == "zip":
        store[storage.upload_key(pid)] = b"zip"
    if with_snapshot:
        made = NOW - (snapshot_age if snapshot_age is not None else age)
        keys = {
            fn: storage.original_key(pid, "desktop", fn)
            for fn in ("page.html", "styles.json", "screenshot.png")
        }
        for k in keys.values():
            store[k] = b"x"
        snap = m.Snapshot(
            project_id=p.id, viewport="desktop", dom_path=keys["page.html"], styles_path=keys["styles.json"],
            screenshot_path=keys["screenshot.png"], expires_at=made + m.ORIGINAL_TTL,
        )  # fmt: skip
        db.add(snap)
        db.flush()
        db.add(
            m.Diagnosis(
                project_id=p.id,
                snapshot_id=snap.id,
                total_score=1,
                removable_score=1,
                pattern_count=0,
                pattern_level=PatternLevel.LOW.value,
                signals=[],
            )  # fmt: skip
        )
        db.flush()
    return p


def _files_of(store, p):
    return [k for k in store if k.startswith(f"originals/{p.id}/")]


def test_purges_originals_after_24h(db, store):
    old = _project(db, store, age=timedelta(hours=25))
    fresh = _project(db, store, age=timedelta(hours=1))

    r = cleanup.purge_expired(NOW)

    assert r.snapshots == 1 and r.projects == 1
    assert _files_of(store, old) == []
    assert db.scalars(select(m.Snapshot).where(m.Snapshot.project_id == old.id)).all() == []
    assert (
        db.scalars(select(m.Diagnosis).where(m.Diagnosis.project_id == old.id)).all() == []
    )  # 원본에서 나온 진단도
    assert db.get(m.Project, old.id).originals_purged_at == NOW  # 프로젝트 행은 남는다
    # 24시간이 안 된 프로젝트는 그대로
    assert len(_files_of(store, fresh)) == 3 and db.get(m.Project, fresh.id).originals_purged_at is None


def test_zip_without_snapshot_is_purged(db, store):
    """업로드했지만 수집이 실패해 스냅샷이 없는 zip도 24시간 뒤 지운다."""
    p = _project(db, store, age=timedelta(hours=24, minutes=1), source_type="zip", with_snapshot=False)
    cleanup.purge_expired(NOW)
    assert _files_of(store, p) == [] and db.get(m.Project, p.id).originals_purged_at == NOW


def test_waits_for_recollected_snapshot(db, store):
    """나중에 다시 수집한 스냅샷이 아직 살아 있으면 그 원본은 지우지 않는다."""
    p = _project(db, store, age=timedelta(hours=30), snapshot_age=timedelta(hours=2))
    r = cleanup.purge_expired(NOW)
    assert r.projects == 0 and len(_files_of(store, p)) == 3
    assert db.get(m.Project, p.id).originals_purged_at is None


def test_idempotent(db, store):
    _project(db, store, age=timedelta(hours=48))
    assert cleanup.purge_expired(NOW).projects == 1
    again = cleanup.purge_expired(NOW)
    assert again.projects == 0 and again.snapshots == 0


def test_project_api_reports_purged(db, store, monkeypatch):
    from fastapi.testclient import TestClient

    from api import deps
    from api.main import app

    p = _project(db, store, age=timedelta(hours=25))
    cleanup.purge_expired(NOW)
    app.dependency_overrides[deps.get_db] = lambda: db
    try:
        body = TestClient(app).get(f"/api/projects/{p.id}").json()
    finally:
        app.dependency_overrides.clear()
    assert body["snapshots"] == [] and body["originals_expired"] is True


def test_results_purged_with_originals(db, store):
    """미리보기 스크린샷·내보내기 묶음에도 원본이 들어 있어 원본과 함께 지운다 (PRD 13절)."""
    p = _project(db, store, age=timedelta(hours=25))
    for f in ("patch.css", "desktop.png", "export.zip"):
        store[storage.result_key(str(p.id), "r1", f)] = b"x"
    cleanup.purge_expired(NOW)
    assert [k for k in store if k.startswith(f"results/{p.id}/")] == []


def test_expired_share_is_purged(db, store):
    from worker.contracts.tokens import Variant

    p = _project(db, store, age=timedelta(hours=1))
    sel = m.Selection(project_id=p.id)
    db.add(sel)
    db.flush()
    r = m.Restyle(
        project_id=p.id, selection_id=sel.id, variant=1, label="bold",
        token_plan=Variant(label="bold", probability=0.3, tokens={}, causes={}), prompt_version="v", model_version="m",
    )  # fmt: skip
    db.add(r)
    db.flush()
    old = m.Share(
        id="old-token",
        restyle_id=r.id,
        label="bold",
        viewports=["desktop"],
        consented_at=NOW,
        expires_at=NOW - timedelta(minutes=1),
    )
    live = m.Share(
        id="live-token",
        restyle_id=r.id,
        label="bold",
        viewports=["desktop"],
        consented_at=NOW,
        expires_at=NOW + timedelta(days=29),
    )
    db.add_all([old, live])
    db.flush()
    for sid in ("old-token", "live-token"):
        store[storage.shared_key(sid, "before-desktop.png")] = b"x"

    rep = cleanup.purge_expired(NOW)
    assert rep.shares == 1
    assert db.get(m.Share, "old-token") is None and db.get(m.Share, "live-token") is not None
    assert storage.shared_key("old-token", "before-desktop.png") not in store
    assert storage.shared_key("live-token", "before-desktop.png") in store
