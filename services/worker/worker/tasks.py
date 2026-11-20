"""RQ 작업 함수. API는 `"worker.tasks.<함수>"` 문자열로 넣는다 (API 이미지에는 Playwright가 없어서 직접 import하지 않음).

진단(#13), 생성(#35) 작업도 여기에 추가한다.
"""

from __future__ import annotations

import uuid

from common import storage
from common.db import models as m
from common.db.session import session_scope
from common.queue import report_error, report_progress
from worker.collector.snapshot import CollectError, Snapshot, capture_url
from worker.collector.upload import read_zip

_FILES = (
    ("page.html", "text/html; charset=utf-8"),
    ("styles.json", "application/json"),
    ("screenshot.png", "image/png"),
)


def _load_project(project_id: str) -> m.Project:
    with session_scope() as s:
        project = s.get(m.Project, uuid.UUID(project_id))
        if project is None:
            raise LookupError(f"project {project_id} 없음")
        return project


def _capture(**kw) -> Snapshot:
    report_progress("페이지 수집 중", 10)
    try:
        return capture_url(**kw)
    except CollectError as e:
        report_error(e.code, e.message, e.hint)
        raise


def _save(project_id: str, snap: Snapshot) -> dict[str, str]:
    """원본 파일은 저장소(originals/…, 24시간)에, 스냅샷 행은 DB에."""
    report_progress("저장 중", 85)
    snapshot_ids: dict[str, str] = {}
    with session_scope() as s:
        for name, cap in snap.captures.items():
            body = {
                "page.html": cap.html.encode("utf-8"),
                "styles.json": cap.tree.model_dump_json().encode("utf-8"),
                "screenshot.png": cap.screenshot,
            }
            keys = {
                fn: storage.put_object(storage.original_key(project_id, name, fn), body[fn], ctype)
                for fn, ctype in _FILES
            }
            row = m.Snapshot(
                project_id=uuid.UUID(project_id),
                viewport=name,
                final_url=snap.final_url,
                http_status=snap.status,
                dom_path=keys["page.html"],
                styles_path=keys["styles.json"],
                screenshot_path=keys["screenshot.png"],
                schema_version=cap.tree.schema_version,
            )
            s.add(row)
            s.flush()
            snapshot_ids[name] = str(row.id)
    return snapshot_ids


def collect_project(project_id: str) -> dict:
    """프로젝트의 URL을 수집한다 (FR-01)."""
    project = _load_project(project_id)
    snap = _capture(url=project.source_url)
    ids = _save(project_id, snap)
    report_progress("완료", 100)
    return {"project_id": project_id, "snapshot_ids": ids, "elapsed_s": round(snap.elapsed_s, 1)}


def collect_zip_project(project_id: str) -> dict:
    """업로드한 zip을 가짜 주소의 사이트로 띄워 수집한다 (FR-02). zip은 API가 저장소에 올려 둔다."""
    _load_project(project_id)
    site = read_zip(storage.get_object(storage.upload_key(project_id)))
    snap = _capture(url=site.entry_url, site=site)
    ids = _save(project_id, snap)
    report_progress("완료", 100)
    return {
        "project_id": project_id,
        "snapshot_ids": ids,
        "elapsed_s": round(snap.elapsed_s, 1),
        "entry": site.entry,
        # 페이지가 불렀지만 zip에 없던 파일. 화면에 '빠진 파일'로 알려 준다
        "missing_files": sorted(set(site.missing))[:50],
        "skipped_files": site.skipped[:50],
    }
