"""RQ 작업 함수. API는 `"worker.tasks.<함수>"` 문자열로 넣는다 (API 이미지에는 Playwright가 없어서 직접 import하지 않음).

진단(#13), 생성(#35) 작업도 여기에 추가한다.
"""

from __future__ import annotations

import uuid

from common import storage
from common.db import models as m
from common.db.session import session_scope
from common.queue import report_error, report_progress
from worker.collector.snapshot import CollectError, capture_url
from worker.reference.from_screenshot import extract_from_screenshots
from worker.reference.from_url import extract_from_tree

_FILES = (
    ("page.html", "text/html; charset=utf-8"),
    ("styles.json", "application/json"),
    ("screenshot.png", "image/png"),
)


def collect_project(project_id: str) -> dict:
    """프로젝트의 URL을 수집해 원본을 저장소에, 스냅샷 행을 DB에 남긴다 (FR-01)."""
    pid = uuid.UUID(project_id)
    with session_scope() as s:
        project = s.get(m.Project, pid)
        if project is None:
            raise LookupError(f"project {project_id} 없음")
        url = project.source_url

    report_progress("페이지 수집 중", 10)
    try:
        snap = capture_url(url)
    except CollectError as e:
        report_error(e.code, e.message, e.hint)
        raise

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
                project_id=pid,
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

    report_progress("완료", 100)
    return {"project_id": project_id, "snapshot_ids": snapshot_ids, "elapsed_s": round(snap.elapsed_s, 1)}


def extract_reference_url(project_id: str, url: str) -> dict:
    """참고 디자인 URL을 수집해 스타일 DNA를 뽑고 style_dnas에 남긴다 (FR-10, #29).

    참고 페이지 원본(HTML·스크린샷)은 저장하지 않는다. DNA에는 색·글꼴·모양·여백 밀도만 있다.
    """
    pid = uuid.UUID(project_id)
    report_progress("참고 페이지 수집 중", 10)
    try:
        snap = capture_url(url)
    except CollectError as e:
        report_error(e.code, e.message, e.hint)
        raise

    report_progress("스타일 추출 중", 70)
    dna = extract_from_tree(snap.captures["desktop"].tree)
    with session_scope() as s:
        row = m.StyleDnaRow(project_id=pid, source_type="url", source_url=snap.final_url, dna=dna)
        s.add(row)
        s.flush()
        dna_id = str(row.id)

    report_progress("완료", 100)
    return {"style_dna_id": dna_id, "dna": dna.model_dump(mode="json")}


def extract_reference_screenshots(project_id: str, keys: list[str]) -> dict:
    """업로드된 참고 스크린샷 1~3장(저장소 키)에서 스타일 DNA를 뽑는다 (FR-10, #30).

    스크린샷은 originals/ 아래에 있어 원본과 같이 24시간 뒤 지워진다.
    """
    pid = uuid.UUID(project_id)
    report_progress("스크린샷 읽는 중", 10)
    images = [storage.get_object(k) for k in keys]
    report_progress("색·스타일 추출 중", 40)
    dna = extract_from_screenshots(images)
    with session_scope() as s:
        row = m.StyleDnaRow(project_id=pid, source_type="screenshot", dna=dna)
        s.add(row)
        s.flush()
        dna_id = str(row.id)
    report_progress("완료", 100)
    return {"style_dna_id": dna_id, "dna": dna.model_dump(mode="json")}
