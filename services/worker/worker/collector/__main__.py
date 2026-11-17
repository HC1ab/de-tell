"""수동 확인용 CLI.

python -m worker.collector https://example.com --out data/snapshots/example
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from worker.collector.schema import DESKTOP, MOBILE
from worker.collector.snapshot import DEFAULT_TIMEOUT_S, CollectError, capture_url


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m worker.collector", description="URL 스냅샷 수집")
    ap.add_argument("url")
    ap.add_argument("--out", type=Path, help="저장 디렉터리 (기본: data/snapshots/<host>-<시각>)")
    ap.add_argument("--viewport", choices=["both", "desktop", "mobile"], default="both")
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    args = ap.parse_args()

    vps = {"both": (DESKTOP, MOBILE), "desktop": (DESKTOP,), "mobile": (MOBILE,)}[args.viewport]
    try:
        snap = capture_url(args.url, viewports=vps, timeout_s=args.timeout)
    except CollectError as e:
        print(f"[실패] {e.code}: {e.message}", file=sys.stderr)
        if e.hint:
            print(f"       {e.hint}", file=sys.stderr)
        return 2

    host = urlsplit(snap.url).hostname or "page"
    out = args.out or Path("data/snapshots") / f"{host}-{datetime.now():%Y%m%d-%H%M%S}"
    snap.save(out)
    print(f"수집 완료 {snap.elapsed_s:.1f}초 → {out}")
    for name, cap in snap.captures.items():
        visible = sum(n.visible for n in cap.tree.nodes)
        families = list(dict.fromkeys(f.family for f in cap.tree.page.fonts))[:5]
        print(
            f"  {name:<8} {cap.viewport.width}px  요소 {len(cap.tree.nodes)}개(보이는 것 {visible})  "
            f"문서 높이 {cap.tree.page.doc_height:.0f}px  글꼴 {families}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
