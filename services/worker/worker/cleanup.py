"""원본 24시간 자동 삭제 (PRD 13절, #21).

1. 만료된 스냅샷(expires_at 지남): 저장소의 원본 파일 3개와 스냅샷 행을 지운다 (그 스냅샷의 진단도 함께 지워짐)
2. 만든 지 24시간이 지난 프로젝트: `originals/{project_id}/`와 `results/{project_id}/`(원본이 들어간 미리보기·내보내기)를
   모두 지우고 originals_purged_at을 남긴다
   (수집이 실패해 스냅샷이 없는 업로드 zip도 여기서 지워진다)

3. 30일 지난 공유 링크(#52): `shared/{share_id}/` 스크린샷과 행을 지운다

프로젝트 행은 남긴다. 화면이 "원본이 만료됐다"를 보여 주고 다시 수집하게 할 수 있게.

    python -m worker.cleanup             # 10분마다 반복 (docker-compose의 cleaner 서비스)
    python -m worker.cleanup --once      # 한 번만
"""

from __future__ import annotations

import argparse
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select

from common import storage
from common.db import models as m
from common.db.session import session_scope

log = logging.getLogger("detell.cleanup")

BATCH = 200


@dataclass
class PurgeReport:
    snapshots: int = 0
    projects: int = 0
    shares: int = 0
    objects: int = 0


def purge_expired(now: datetime | None = None, *, batch: int = BATCH) -> PurgeReport:
    now = now or datetime.now(UTC)
    report = PurgeReport()

    with session_scope() as s:
        expired = s.scalars(select(m.Snapshot).where(m.Snapshot.expires_at <= now).limit(batch)).all()
        keys = [k for snap in expired for k in (snap.dom_path, snap.styles_path, snap.screenshot_path)]
        # 파일을 먼저 지운다. 실패하면 행이 남아 다음 회차에 다시 시도한다
        report.objects += storage.delete_keys(keys)
        for snap in expired:
            s.delete(snap)
        report.snapshots = len(expired)

    with session_scope() as s:
        cutoff = now - m.ORIGINAL_TTL
        projects = s.scalars(
            select(m.Project)
            .where(m.Project.originals_purged_at.is_(None), m.Project.created_at <= cutoff)
            .limit(batch)
        ).all()
        for p in projects:
            # 나중에 다시 수집해 아직 만료되지 않은 스냅샷이 있으면 그 스냅샷이 만료될 때까지 기다린다
            alive = s.scalar(
                select(m.Snapshot.id)
                .where(m.Snapshot.project_id == p.id, m.Snapshot.expires_at > now)
                .limit(1)
            )
            if alive is not None:
                continue
            report.objects += storage.delete_prefix(f"{storage.ORIGINALS_PREFIX}/{p.id}/")
            # 결과물에도 원본 복사본이 들어 있다 (패치를 적용한 사이트 스크린샷, zip 프로젝트 내보내기의 원본 파일).
            # PRD 13절에 따라 원본과 함께 지운다. 공유 링크용으로 동의받아 남기는 건 shared/ (#52)
            report.objects += storage.delete_prefix(f"{storage.RESULTS_PREFIX}/{p.id}/")
            p.originals_purged_at = now
            report.projects += 1
    # 3. 30일 지난 공유 링크 (#52): shared/{id}/ 스크린샷과 행
    with session_scope() as s:
        shares = s.scalars(select(m.Share).where(m.Share.expires_at <= now).limit(batch)).all()
        for sh in shares:
            report.objects += storage.delete_prefix(f"{storage.SHARED_PREFIX}/{sh.id}/")
            s.delete(sh)
        report.shares = len(shares)
    return report


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m worker.cleanup", description="원본 24시간 자동 삭제")
    ap.add_argument("--interval", type=int, default=600, help="반복 간격(초)")
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    if storage.ensure_lifecycle():
        log.info("버킷 수명 규칙 설정됨 (originals/ 2일, shared/ 31일 안전망)")
    else:
        log.warning("저장소가 버킷 수명 규칙을 지원하지 않음. 정리 작업만으로 삭제한다")

    while True:
        try:
            r = purge_expired()
            if r.snapshots or r.projects or r.shares:
                # 개인정보 보호: 주소·파일 내용은 남기지 않고 개수만 기록
                log.info(
                    "정리: 스냅샷 %d개, 프로젝트 %d개, 공유 %d개, 파일 %d개",
                    r.snapshots,
                    r.projects,
                    r.shares,
                    r.objects,
                )
        except Exception:
            log.exception("정리 작업 실패. 다음 회차에 다시 시도")
        if args.once:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
