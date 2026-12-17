"""RQ 작업 함수. API는 `"worker.tasks.<함수>"` 문자열로 넣는다 (API 이미지에는 Playwright가 없어서 직접 import하지 않음).

진단(#13), 생성(#35) 작업도 여기에 추가한다.
"""

from __future__ import annotations

import json
import uuid

from rq.timeouts import JobTimeoutException
from sqlalchemy import select

from common import storage
from common.db import models as m
from common.db.session import session_scope
from common.queue import report_error, report_progress
from worker.collector.schema import StyleTree
from worker.collector.snapshot import CollectError, Snapshot, capture_url
from worker.collector.upload import read_zip
from worker.contracts.diagnosis import signal_deltas
from worker.reference.from_screenshot import extract_from_screenshots
from worker.reference.from_url import extract_from_tree
from worker.signals.base import diagnose
from worker.signals.candidates import run_candidates
from worker.verdict import judge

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
    except JobTimeoutException:
        # 워커가 밀려 작업 제한(COLLECT_TIMEOUT_S)에 먼저 걸려도 'INTERNAL' 대신 zip 안내가 나가게 (#113)
        e = CollectError("TIMEOUT", "제한 시간 안에 페이지를 수집하지 못했습니다.")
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


# ───────────────────────── 3안 생성 (#35) ─────────────────────────

RESTYLE_TIMEOUT_S = 240  # 파이프라인 3분(FR-12) + 불러오기·저장


def load_snapshot(project_id: str) -> tuple[Snapshot, object | None]:
    """저장해 둔 원본으로 Snapshot을 다시 만든다. zip 업로드 프로젝트면 사이트(ZipSite)도 함께."""
    from worker.collector.schema import DESKTOP, MOBILE, StyleTree
    from worker.collector.snapshot import ViewportCapture

    vps = {"desktop": DESKTOP, "mobile": MOBILE}
    with session_scope() as s:
        project = s.get(m.Project, uuid.UUID(project_id))
        if project is None:
            raise LookupError(f"project {project_id} 없음")
        rows = s.query(m.Snapshot).filter(m.Snapshot.project_id == project.id).all()
        is_zip = project.source_type == "zip"
        if project.originals_purged_at is not None or not rows:
            raise CollectError("ORIGINALS_EXPIRED", "원본이 없습니다. 다시 수집해 주세요.")
    snap = Snapshot(
        url=rows[0].final_url or "",
        final_url=rows[0].final_url or "",
        status=rows[0].http_status,
        elapsed_s=0,
    )
    for row in rows:
        snap.captures[row.viewport] = ViewportCapture(
            viewport=vps[row.viewport],
            html=storage.get_object(row.dom_path).decode("utf-8"),
            tree=StyleTree.model_validate_json(storage.get_object(row.styles_path)),
            screenshot=b"",
        )
    site = read_zip(storage.get_object(storage.upload_key(project_id))) if is_zip else None
    return snap, site


def restyle_project(selection_id: str) -> dict:
    """선택값으로 3안을 만들어 저장한다 (FR-12·13·14·16~19)."""
    from worker import pipeline
    from worker.collector.render import Renderer
    from worker.contracts.selection import Locks, Selection
    from worker.planner.plan import PlanError

    with session_scope() as s:
        sel = s.get(m.Selection, uuid.UUID(selection_id))
        if sel is None:
            raise LookupError(f"selection {selection_id} 없음")
        project_id = str(sel.project_id)
        selection = Selection(
            locks=sel.locks or Locks(), mood=sel.mood, main_color=sel.main_color, preset=sel.preset,
            reference_dna_id=str(sel.reference_dna_id) if sel.reference_dna_id else None,
            reference_attrs=sel.reference_attrs or [], reference_strength=sel.reference_strength, strength=sel.strength,
        )  # fmt: skip
        dna_row = s.get(m.StyleDnaRow, sel.reference_dna_id) if sel.reference_dna_id else None
        dna = dna_row.dna if dna_row else None
        ref_url = dna_row.source_url if dna_row and dna_row.source_type == "url" else None

    report_progress("원본 불러오는 중", 2)
    try:
        snap, site = load_snapshot(project_id)
    except CollectError as e:
        report_error(e.code, e.message, e.hint)
        raise

    # 참고 가드(#44)의 에셋·배치 검사용 참고 페이지 트리. 저장하지 않으므로 다시 수집하고, 그 시간만큼 제한을 줄인다 (#92-3·4)
    ref_snap, ref_elapsed = _recollect_reference(ref_url) if ref_url else (None, 0.0)

    try:
        with Renderer(site=site) as renderer:
            result = pipeline.restyle(
                snap, selection, renderer=renderer, dna=dna, reference_snapshot=ref_snap,
                time_limit_s=max(pipeline.TIME_LIMIT_S - ref_elapsed, 0), progress=report_progress,
            )  # fmt: skip
    except CollectError as e:
        report_error(e.code, e.message, e.hint)
        raise
    except NotImplementedError:
        # 개발 중: 아직 stub인 단계가 있다. 화면 연동 때 원인을 알 수 있게 (INTERNAL 대신)
        report_error("NOT_READY", "3안 생성 기능이 아직 준비 중입니다.")
        raise
    except PlanError:
        # 1회차 토큰 계획에서 재요청 후에도 쓸 수 있는 안이 없음 (다시 뽑기 회차는 직전 안을 유지해 여기로 오지 않는다)
        report_error(
            "PLAN_FAILED",
            "이번에는 3안을 만들지 못했습니다.",
            "같은 선택으로 다시 시도하거나 색감·프리셋을 바꿔 보세요.",
        )
        raise

    report_progress("저장 중", 97)
    ids: list[str] = []
    with session_scope() as s:
        for i, v in enumerate(result.variants, start=1):
            row = m.Restyle(
                project_id=uuid.UUID(project_id), selection_id=uuid.UUID(selection_id), variant=i,
                label=v.variant.label, token_plan=v.variant, style_vector=v.vector, visible=v.visible,
                score_after=v.diagnosis_after.total_score if v.diagnosis_after else None,
                signal_scores=signal_deltas(result.diagnosis, v.diagnosis_after),
                prompt_version=result.plan.prompt_version, model_version=result.plan.model_version,
            )  # fmt: skip
            s.add(row)
            s.flush()
            rid = str(row.id)
            row.css_patch_path = storage.put_object(
                storage.result_key(project_id, rid, "patch.css"),
                v.patch.css.encode("utf-8"),
                "text/css; charset=utf-8",
            )
            if v.patch.inline:  # 패치로 못 덮는 인라인 값 (내보내기 README 안내용, #25)
                storage.put_object(
                    storage.result_key(project_id, rid, "inline.json"),
                    json.dumps([e.model_dump() for e in v.patch.inline], ensure_ascii=False).encode("utf-8"),
                    "application/json",
                )
            if v.patch.suggestions:  # 고치지 않고 제안만 하는 것 (상투 문구 대안·라벨 삭제 등, #38)
                storage.put_object(
                    storage.result_key(project_id, rid, "suggestions.json"),
                    json.dumps(
                        [e.model_dump(mode="json") for e in v.patch.suggestions], ensure_ascii=False
                    ).encode("utf-8"),
                    "application/json",
                )
            storage.put_object(
                storage.result_key(project_id, rid, "tokens.json"),
                json.dumps(v.tokens.to_dtcg(), ensure_ascii=False).encode("utf-8"),
                "application/json",
            )
            for name, cap in v.captures.items():
                storage.put_object(
                    storage.result_key(project_id, rid, f"{name}.png"), cap.screenshot, "image/png"
                )
            for g in v.guards:
                attempts = (
                    v.fix_rounds
                    if g.kind == "regate"
                    else result.plan_rounds
                    if g.kind in ("diversity", "cliche")
                    else 1
                )
                row.guard_checks.append(
                    m.GuardCheck(kind=g.kind.value, passed=g.passed, attempts=attempts, result=g)
                )
            for c in v.patch.changes:
                row.changes.append(
                    m.Change(
                        cause_type=c.cause.type.value,
                        cause_id=c.cause.id,
                        selector=c.selector,
                        property=c.property,
                        before=c.before,
                        after=c.after,
                    )  # fmt: skip
                )
            ids.append(rid)

    report_progress("완료", 100)
    return {
        "selection_id": selection_id,
        "restyle_ids": ids,
        "visible": sum(v.visible for v in result.variants),
        "timed_out": result.timed_out,
        "remaining_signals": result.remaining_signals,
        "plan_rounds": result.plan_rounds,
        "timings": result.timings,
        "skipped": result.skipped,  # 시간이 모자라 줄인 일 (fix_round·plan_round)
        "reference_tree": ref_snap is not None,
    }


def _recollect_reference(url: str) -> tuple[Snapshot | None, float]:
    """참고 URL의 데스크톱만 다시 수집한다. 실패하면 None (참고 가드가 스타일 거리만 본다)."""
    import time

    from worker.collector.schema import DESKTOP
    from worker.utils.config import load_yaml

    report_progress("참고 페이지 확인 중", 3)
    t = time.monotonic()
    try:
        snap = capture_url(
            url, viewports=(DESKTOP,), timeout_s=load_yaml("pipeline.yaml")["reference_recollect_timeout_s"]
        )
    except CollectError:
        snap = None
    return snap, time.monotonic() - t


# ───────────────────────── 진단 (#13) ─────────────────────────


def _latest_snapshots(s, pid: uuid.UUID) -> dict[str, m.Snapshot]:
    """뷰포트별 가장 최근 스냅샷."""
    rows = s.scalars(
        select(m.Snapshot).where(m.Snapshot.project_id == pid).order_by(m.Snapshot.created_at.desc())
    ).all()
    out: dict[str, m.Snapshot] = {}
    for r in rows:
        out.setdefault(r.viewport, r)
    return out


def diagnose_project(project_id: str, locked: list[str] | None = None) -> dict:
    """최근 스냅샷의 스타일 트리로 17개 신호를 판정해 diagnoses에 저장한다 (FR-04)."""
    pid = uuid.UUID(project_id)
    report_progress("스타일 트리 읽는 중", 10)
    with session_scope() as s:
        project = s.get(m.Project, pid)
        if project is not None and project.originals_purged_at is not None:
            report_error("ORIGINALS_EXPIRED", "원본이 없습니다. 다시 수집해 주세요.")
            raise CollectError("ORIGINALS_EXPIRED", "원본이 없습니다. 다시 수집해 주세요.")
        snaps = _latest_snapshots(s, pid)
        if "desktop" not in snaps:
            report_error("NOT_COLLECTED", "수집된 페이지가 없습니다. 먼저 URL을 수집해 주세요.")
            raise LookupError(f"project {project_id}: 데스크톱 스냅샷 없음")
        paths = {vp: (row.id, row.styles_path) for vp, row in snaps.items()}

    trees = {vp: StyleTree.model_validate_json(storage.get_object(path)) for vp, (_, path) in paths.items()}

    report_progress("신호 판정 중", 40)
    result = diagnose(trees["desktop"], trees.get("mobile"), locked=locked or [])
    # 'AI 같다' 판정 (#110): 후보 신호까지 재서 빌더·디자이너 기준점 중 가장 가까운 쪽
    verdict = judge(result, run_candidates(trees["desktop"], locked=locked or []), trees["desktop"])

    report_progress("저장 중", 90)
    with session_scope() as s:
        row = m.Diagnosis(
            project_id=pid,
            snapshot_id=paths["desktop"][0],
            total_score=result.total_score,
            removable_score=result.removable_score,
            pattern_count=result.pattern_count,
            pattern_level=result.pattern_level.value,
            signals=result.signals,
            verdict=verdict,
        )
        s.add(row)
        s.flush()
        diagnosis_id = str(row.id)

    report_progress("완료", 100)
    return {
        "project_id": project_id,
        "diagnosis_id": diagnosis_id,
        "total_score": result.total_score,
        "looks_ai": verdict.looks_ai if verdict else None,
    }


# ───────────────────────── 참고 디자인 (#29) ─────────────────────────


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
