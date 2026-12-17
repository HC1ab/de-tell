"""3안 생성 끝까지 걸리는 시간 점검 (#35 완료 조건, #50 데모 리허설).

실제 사이트를 수집하고 3안을 만들어, 3안 생성(파이프라인 전체)이 3분(FR-12) 안에 끝나는지 본다.
수집은 앞 단계(FR-01, 60초 제한)라 따로 재서 함께 적는다 (end_to_end_s = 수집 + 생성).
DB·큐 없이 워커 함수만 부른다. LLM 설정(LLM_PROVIDER·LLM_MODEL·LLM_API_KEY)이 필요하다.

    python eval/e2e_restyle.py --sites ai01 ai30          # datasets/tuning_sites.csv의 id
    python eval/e2e_restyle.py https://example.com
    python eval/e2e_restyle.py --sites ai01 --fake-plan 15  # LLM 없이: 고정 계획 + 15초 지연 (LLM 외 시간만 확인)

- 테스트 사이트 20개(#5)는 쓰지 않는다 (PRD 14.9절)
- --fake-plan 결과는 시간 점검용이다. 3안이 늘 같아 다양성 검사가 실패하고 다시 뽑기를 끝까지 돈다 (최악 쪽 시간)
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITES = ROOT / "datasets" / "tuning_sites.csv"
LIMIT_S = 180.0  # FR-12 '3분 안에 3안'
LLM_ENV = ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY")


def summarize(
    url: str, result, collect_s: float, total_s: float, planner: str, limit_s: float = LIMIT_S
) -> dict:
    """한 사이트 결과를 한 줄 기록으로. result는 worker.pipeline.PipelineResult."""
    visible = sum(v.visible for v in result.variants)
    restyle_s = result.timings.get("total", total_s - collect_s)
    return {
        "url": url,
        "planner": planner,
        "ok": restyle_s <= limit_s and visible > 0,
        "restyle_s": round(restyle_s, 1),
        "collect_s": round(collect_s, 1),
        "end_to_end_s": round(total_s, 1),
        "timings": result.timings,  # 단계별 (diagnose·render·plan·patch·guards·total)
        "timed_out": result.timed_out,
        "skipped": result.skipped,
        "plan_rounds": result.plan_rounds,
        "visible": visible,
        "score_before": result.diagnosis.total_score,
        "variants": [
            {
                "label": v.variant.label,
                "visible": v.visible,
                "fix_rounds": v.fix_rounds,
                "score_after": v.diagnosis_after.total_score if v.diagnosis_after else None,
                "guards": {g.kind.value: g.passed for g in v.guards},
                "changes": len(v.patch.changes),
                "suggestions": len(v.patch.suggestions),
            }
            for v in result.variants
        ],
        "remaining_signals": result.remaining_signals,
    }


def _fake_planner(delay_s: float):
    """LLM 없이 시간만 볼 때 쓰는 고정 계획. 지연은 실제 LLM 응답 시간 대신 (#141: 7.5~20초)."""
    from worker.contracts.tokens import Cause, CauseType, TokenPlan, TokenRole, Variant

    rows = [
        ("conservative", "#1f6f5c", "#b4532a", "8px"),
        ("balanced", "#2b4c7e", "#d08c2f", "4px"),
        ("bold", "#8a2d3b", "#2f8f83", "0px"),
    ]

    def plan(*a, **kw):
        time.sleep(delay_s)
        s01, s12 = [Cause(type=CauseType.SIGNAL, id="S01")], [Cause(type=CauseType.SIGNAL, id="S12")]
        return TokenPlan(
            variants=[
                Variant(
                    label=label,
                    probability=0.3,
                    tokens={TokenRole.PRIMARY: p, TokenRole.ACCENT: a, TokenRole.RADIUS_CARD: r},
                    causes={TokenRole.PRIMARY: s01, TokenRole.ACCENT: s01, TokenRole.RADIUS_CARD: s12},
                )  # fmt: skip
                for label, p, a, r in rows
            ],
            prompt_version="fake",
            model_version="fake",
        )

    return plan


def run(urls: list[str], fake_plan: float | None) -> list[dict]:
    from worker import pipeline
    from worker.collector.render import Renderer
    from worker.collector.snapshot import capture_url
    from worker.contracts.selection import Selection

    if fake_plan is not None:
        pipeline.plan_tokens = _fake_planner(fake_plan)
        planner = f"fake({fake_plan:g}s)"
    elif all(os.environ.get(k) for k in LLM_ENV):
        planner = f"{os.environ['LLM_PROVIDER']}/{os.environ['LLM_MODEL']}"
    else:
        sys.exit("LLM 설정이 없습니다 (LLM_PROVIDER·LLM_MODEL·LLM_API_KEY). 시간만 보려면 --fake-plan 15")

    out = []
    for url in urls:
        t0 = time.monotonic()
        try:
            snap = capture_url(url)
            collect_s = time.monotonic() - t0
            with Renderer() as renderer:  # tasks.restyle_project와 같은 방식
                result = pipeline.restyle(snap, Selection(), renderer=renderer)
        except Exception as e:  # noqa: BLE001 - 사이트 하나가 실패해도 나머지는 돈다
            out.append({"url": url, "planner": planner, "ok": False, "error": repr(e)})
            continue
        out.append(summarize(url, result, collect_s, time.monotonic() - t0, planner))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("urls", nargs="*")
    ap.add_argument("--sites", nargs="*", default=[], help="datasets/tuning_sites.csv의 id")
    ap.add_argument("--fake-plan", type=float, metavar="SECONDS", help="LLM 대신 고정 계획 (지연 초)")
    args = ap.parse_args()

    by_id = {r["id"]: r["url"] for r in csv.DictReader(SITES.open(encoding="utf-8"))}
    missing = [s for s in args.sites if s not in by_id]
    if missing:
        sys.exit(f"tuning_sites.csv에 없는 id: {missing}")
    urls = [by_id[s] for s in args.sites] + args.urls
    if not urls:
        ap.error("URL이나 --sites를 주세요")

    rows = run(urls, args.fake_plan)
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))
    ok = sum(r["ok"] for r in rows)
    print(f"# {ok}/{len(rows)} 사이트가 {LIMIT_S:.0f}초 안에 보이는 안을 만들었다", file=sys.stderr)
    sys.exit(0 if ok == len(rows) else 1)


if __name__ == "__main__":
    main()
