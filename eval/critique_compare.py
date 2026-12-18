"""비전 비평 유무에 따른 튜닝 지표 비교 (#55 완료 조건, PRD 9절).

같은 수집 결과로 3안 생성을 비평 끔·켬으로 번갈아 돌려 지표를 나란히 적는다.
비평은 다시 뽑을 때만 쓰이므로, 다시 뽑기가 없었던 회차는 두 조건이 같은 결과다 (critiqued=0).

    python eval/critique_compare.py --sites ai01 ai30 --repeat 2

- 튜닝 사이트(datasets/tuning_sites.csv)만 쓴다. 테스트 20개는 쓰지 않는다 (14.9절)
- LLM 설정(.env)과 few-shot 이미지(eval/capture_critique_examples.py)가 필요하다
- 지표: 보이는 안 수, 수정 후 '없앨 수 있는' 점수 평균, 남은 신호 수, 다양성·클리셰 통과 안 수, 다시 뽑기 회차, 시간
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
SITES = ROOT / "datasets" / "tuning_sites.csv"


def metrics(result, seconds: float) -> dict:
    """PipelineResult 하나 → 지표."""
    from worker.contracts.guards import GuardKind

    vs = result.variants
    after = [v.diagnosis_after.removable_score for v in vs if v.diagnosis_after]

    def passed(kind: GuardKind) -> int:
        return sum(bool((g := v.guard(kind)) and g.passed) for v in vs)

    return {
        "visible": sum(v.visible for v in vs),
        "removable_after": round(mean(after), 1) if after else None,
        "remaining": len(result.remaining_signals),
        "diversity_ok": passed(GuardKind.DIVERSITY),
        "cliche_ok": passed(GuardKind.CLICHE),
        "plan_rounds": result.plan_rounds,
        "critiqued": sum(v.critique is not None for v in vs),
        "critique_items": sum(len(v.critique.items) for v in vs if v.critique),
        "seconds": round(seconds, 1),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sites", nargs="+", required=True, help="datasets/tuning_sites.csv의 id")
    ap.add_argument("--repeat", type=int, default=1, help="조건마다 반복 (LLM 답이 매번 달라서)")
    args = ap.parse_args()

    from worker import pipeline
    from worker.collector.render import Renderer
    from worker.collector.snapshot import capture_url
    from worker.contracts.selection import Selection
    from worker.llm import get_client
    from worker.planner import critique

    if get_client() is None:
        sys.exit("LLM 설정이 없습니다 (LLM_PROVIDER·LLM_MODEL·LLM_API_KEY)")
    if not any(critique.examples_dir().glob("*.jpg")):
        print("# few-shot 이미지가 없어 설명만 보냅니다 (eval/capture_critique_examples.py)", file=sys.stderr)
    by_id = {r["id"]: r["url"] for r in csv.DictReader(SITES.open(encoding="utf-8"))}
    if bad := [s for s in args.sites if s not in by_id]:
        sys.exit(f"tuning_sites.csv에 없는 id: {bad}")

    rows = []
    for sid in args.sites:
        snap = capture_url(by_id[sid])
        for n in range(args.repeat):
            for on in (False, True):  # 번갈아 돌려 시간대에 따른 LLM 속도 차이를 나눠 갖게
                critique.enabled = lambda on=on: on
                t = time.monotonic()
                try:
                    with Renderer() as renderer:
                        result = pipeline.restyle(snap, Selection(), renderer=renderer)
                except Exception as e:  # noqa: BLE001 - 무료 등급 503 등. 기록하고 다음 회차로
                    print(
                        json.dumps(
                            {"site": sid, "run": n + 1, "critique": on, "error": repr(e)[:200]},
                            ensure_ascii=False,
                        ),
                        flush=True,
                    )
                    continue
                row = {"site": sid, "run": n + 1, "critique": on, **metrics(result, time.monotonic() - t)}
                rows.append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)

    cols = ["visible", "removable_after", "remaining", "diversity_ok", "cliche_ok", "plan_rounds", "seconds"]
    print("\n| 조건 | 보이는 안 | 수정 후 점수 | 남은 신호 | 다양성 통과 | 클리셰 통과 | 다시 뽑기 | 시간 |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for on in (False, True):
        rs = [r for r in rows if r["critique"] is on]
        print(f"| 비평 {'켬' if on else '끔'} | " + " | ".join(str(_avg(rs, k)) for k in cols) + " |")


def _avg(rows: list[dict], key: str) -> float | None:
    xs = [r[key] for r in rows if r[key] is not None]
    return round(mean(xs), 1) if xs else None


if __name__ == "__main__":
    main()
