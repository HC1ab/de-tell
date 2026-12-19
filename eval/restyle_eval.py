"""튜닝 지표(PRD 9절)와 생성 쪽 성공 지표(11·13절) 계산 (#31).

    # 1) 튜닝용 10개 사이트 × eval/conditions.yaml 조건으로 3안 생성 (네트워크·LLM 필요)
    python eval/restyle_eval.py run                       # → data/eval/runs/<prompt_version>.jsonl
    python eval/restyle_eval.py run --only ai03 ai07

    # 2) 지표 표와 버전 비교 (기준선 대비 채택 여부)
    python eval/restyle_eval.py score data/eval/runs/baseline.jsonl data/eval/runs/v2.jsonl

- 사이트 목록: datasets/tuning_sites.csv (id,url). 테스트 사이트 20개는 넣지 않는다 (PRD 14.9절)
- 실행 결과는 한 줄에 한 번(사이트 × 조건)인 JSONL. 형식은 RunRecord 참고. 파이프라인(#35)이 아직 없으면
  error만 남는다
- 채택 규칙 (9절): 지표 순서 1→4로 보며, 앞 순서 지표가 나빠지면 뒤 지표가 좋아져도 채택하지 않는다
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter
from itertools import combinations
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
SITES = ROOT / "datasets" / "tuning_sites.csv"
CONDITIONS = ROOT / "eval" / "conditions.yaml"
RUNS = ROOT / "data" / "eval" / "runs"

# (순서, 지표 키, 좋은 방향 +1 높을수록 / -1 낮을수록, 표 이름)
METRICS: list[tuple[int, str, int, str]] = [
    (1, "preservation_pass_rate", +1, "보존 검증 통과율"),
    (1, "plan_violation_rate", -1, "토큰 계획 형식 위반율"),
    (2, "lock_violations", -1, "잠금 위반 수"),
    (2, "choice_violations", -1, "사용자 선택 위반 수"),
    (3, "removable_removal_rate", +1, "없앨 수 있는 점수 제거율"),
    (3, "regate_rounds", -1, "재진단 보정 횟수 (평균)"),
    (4, "min_pair_distance", +1, "3안 간 최소 거리 (평균)"),
    (4, "diversity_pass_rate", +1, "다양성 기준 충족률"),
    (4, "cliche_hit_rate", -1, "새 클리셰 해당률"),
    (4, "combo_concentration", -1, "조합 집중도"),
    (4, "cross_site_distance_gain", +1, "결과물 간 거리 − 원본 간 거리"),
    (9, "elapsed_s", -1, "생성 시간 (초, 참고)"),
    (9, "cost_usd", -1, "1회 비용 (USD, 참고)"),
]
TOLERANCE = 1e-9


# ───────────── 지표 (순수 함수) ─────────────


def _variants(records: list[dict]) -> list[dict]:
    return [v for r in records if not r.get("error") for v in r.get("variants", [])]


def _guard(v: dict, kind: str) -> dict | None:
    return (v.get("guards") or {}).get(kind)


def _avg(xs: list[float]) -> float | None:
    return round(mean(xs), 4) if xs else None


def compute_metrics(records: list[dict]) -> dict[str, float | None]:
    """RunRecord 목록 → 지표. 값을 낼 수 없으면 None."""
    from worker.contracts.style import StyleVector
    from worker.guards.diversity import distance

    ok = [r for r in records if not r.get("error")]
    vs = _variants(records)
    out: dict[str, float | None] = {"runs": len(records), "errors": len(records) - len(ok)}

    out["preservation_pass_rate"] = _avg([1.0 if v.get("visible") else 0.0 for v in vs])
    out["plan_violation_rate"] = _avg([0.0 if r.get("plan_valid", True) else 1.0 for r in ok])
    out["lock_violations"] = float(sum(v.get("lock_violations", 0) for v in vs)) if vs else None
    out["choice_violations"] = float(sum(v.get("choice_violations", 0) for v in vs)) if vs else None

    rem = [
        (v["removable_before"] - v["removable_after"]) / v["removable_before"]
        for v in vs
        if v.get("removable_before") and v.get("removable_after") is not None
    ]
    out["removable_removal_rate"] = _avg(rem)
    out["regate_rounds"] = _avg([float(v.get("regate_rounds", 0)) for v in vs])

    mins, div = [], []
    for r in ok:
        vecs = [StyleVector(**v["style_vector"]) for v in r.get("variants", []) if v.get("style_vector")]
        if len(vecs) >= 2:
            mins.append(min(distance(a, b) for a, b in combinations(vecs, 2)))
        g = [_guard(v, "diversity") for v in r.get("variants", [])]
        if any(g):
            div.append(1.0 if all(x and x.get("passed") for x in g if x) else 0.0)
    out["min_pair_distance"] = _avg(mins)
    out["diversity_pass_rate"] = _avg(div)
    cl = [_guard(v, "cliche") for v in vs]
    out["cliche_hit_rate"] = _avg([0.0 if g.get("passed") else 1.0 for g in cl if g])

    combos = [v["combo"] for v in vs if v.get("combo")]
    out["combo_concentration"] = round(max(Counter(combos).values()) / len(combos), 4) if combos else None

    # 서로 다른 사이트 결과 쌍의 평균 거리 − 원본 쌍의 평균 거리 (클수록 결과가 덜 비슷함, 11절)
    by_site: dict[str, dict] = {}
    for r in ok:
        if r.get("original_vector") and r.get("variants") and r["variants"][0].get("style_vector"):
            by_site.setdefault(r["site"], {"orig": r["original_vector"], "res": []})
            by_site[r["site"]]["res"] += [v["style_vector"] for v in r["variants"] if v.get("style_vector")]
    sites = list(by_site)
    if len(sites) >= 2:
        res_d, orig_d = [], []
        for a, b in combinations(sites, 2):
            orig_d.append(distance(StyleVector(**by_site[a]["orig"]), StyleVector(**by_site[b]["orig"])))
            res_d += [
                distance(StyleVector(**x), StyleVector(**y))
                for x in by_site[a]["res"]
                for y in by_site[b]["res"]
            ]
        out["cross_site_distance_gain"] = round(mean(res_d) - mean(orig_d), 4)
    else:
        out["cross_site_distance_gain"] = None

    out["elapsed_s"] = _avg([r["elapsed_s"] for r in ok if r.get("elapsed_s") is not None])
    out["cost_usd"] = _avg([r["cost_usd"] for r in ok if r.get("cost_usd") is not None])
    return out


def compare(baseline: dict, candidate: dict) -> tuple[bool, str]:
    """9절 채택 규칙. (채택 여부, 이유)."""
    for tier in (1, 2, 3, 4):
        worse, better = [], []
        for t, key, sign, name in METRICS:
            if t != tier or baseline.get(key) is None or candidate.get(key) is None:
                continue
            d = (candidate[key] - baseline[key]) * sign
            if d < -TOLERANCE:
                worse.append(name)
            elif d > TOLERANCE:
                better.append(name)
        if worse:
            return False, f"{tier}순위 지표가 나빠짐: {', '.join(worse)}"
        if better:
            return True, f"{tier}순위 지표가 좋아짐: {', '.join(better)}"
    return False, "달라진 지표 없음"


def report(runs: dict[str, list[dict]]) -> str:
    """버전 이름 → 기록. 첫 버전을 기준선으로 본다."""
    names = list(runs)
    metrics = {n: compute_metrics(r) for n, r in runs.items()}
    lines = ["| 순서 | 지표 | " + " | ".join(names) + " |", "| --- | --- |" + " --- |" * len(names)]
    for tier, key, _, label in METRICS:
        vals = ["-" if metrics[n].get(key) is None else f"{metrics[n][key]:g}" for n in names]
        lines.append(f"| {tier if tier < 9 else '참고'} | {label} | " + " | ".join(vals) + " |")
    lines.append("")
    counts = [f"{n}: {metrics[n]['runs']}회(오류 {metrics[n]['errors']})" for n in names]
    lines.append("실행 " + ", ".join(counts))
    for n in names[1:]:
        ok, why = compare(metrics[names[0]], metrics[n])
        lines.append(f"- {n}: {'채택' if ok else '채택 안 함'} ({why})")
    return "\n".join(lines)


# ───────────── 실행 ─────────────


def record_from_results(
    site: str, condition: str, selection, snapshot, results, elapsed: float, plan=None, before=None
) -> dict:
    """파이프라인 결과(VariantResult 목록) → RunRecord. before는 파이프라인이 낸 수정 전 진단 (없으면 다시 진단)."""
    from worker.guards.diversity import style_vector
    from worker.presets import load_presets
    from worker.signals.base import diagnose
    from worker.tokens.bind import bind_tokens

    desktop = snapshot.captures["desktop"].tree
    before = before or diagnose(desktop, snapshot.captures["mobile"].tree, locked=selection.locks.selectors)
    original = bind_tokens(desktop, selection.locks)
    preset = load_presets().get(selection.preset) if selection.preset else None
    locked_roles = {role: t.value for role, t in original.tokens.items() if t.locked}
    variants = []
    for r in results:
        vec = style_vector(r.tokens)
        # 잠근 토큰(잠근 색 포함, bind_tokens가 locked로 표시)의 값이 바뀌면 위반
        lock_v = sum(1 for role, val in locked_roles.items() if r.tokens.tokens[role].value != val)
        choice_v = len(preset.violations(vec)) if preset else 0
        variants.append(
            {
                "label": r.variant.label,
                "visible": r.visible,
                "guards": {g.kind.value: g.model_dump(mode="json") for g in r.guards},
                "regate_rounds": next(
                    (g.details.get("rounds", 0) for g in r.guards if g.kind == "regate"), 0
                ),
                "lock_violations": lock_v,
                "choice_violations": choice_v,
                "removable_before": before.removable_score,
                "removable_after": r.diagnosis_after.removable_score if r.diagnosis_after else None,
                # 13절 '신호 점수 감소' (#48)
                "total_before": before.total_score,
                "total_after": r.diagnosis_after.total_score if r.diagnosis_after else None,
                "style_vector": vec.model_dump(mode="json"),
                "combo": f"{selection.preset or '-'}|{selection.mood or '-'}|{vec.font_class.value}",
            }
        )
    return {
        "site": site,
        "condition": condition,
        "prompt_version": getattr(plan, "prompt_version", None),
        "model_version": getattr(plan, "model_version", None),
        "plan_valid": not getattr(plan, "violations", None),  # 재요청·값 버림이 한 번도 없었나 (#26)
        "plan_violations": list(getattr(plan, "violations", None) or []),
        "elapsed_s": round(elapsed, 1),
        "original_vector": style_vector(original).model_dump(mode="json"),
        "variants": variants,
    }


def run(only: list[str] | None, version: str) -> Path:
    import yaml

    from worker.collector.render import Renderer
    from worker.collector.snapshot import capture_url
    from worker.contracts.selection import Selection
    from worker.pipeline import restyle

    sites = list(csv.DictReader(SITES.open(encoding="utf-8")))
    if only:
        sites = [s for s in sites if s["id"] in only]
    conditions = yaml.safe_load(CONDITIONS.read_text(encoding="utf-8"))["conditions"]
    RUNS.mkdir(parents=True, exist_ok=True)
    out = RUNS / f"{version}.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for s in sites:
            try:
                snap = capture_url(s["url"])
            except Exception as e:  # noqa: BLE001 - 사이트 하나가 실패해도 나머지는 돈다
                f.write(
                    json.dumps({"site": s["id"], "condition": "*", "error": repr(e)}, ensure_ascii=False)
                    + "\n"
                )
                continue
            for name, cond in conditions.items():
                sel = Selection(**(cond.get("selection") or {}))
                t0 = time.monotonic()
                try:
                    with Renderer() as renderer:  # 워커(tasks.restyle_project)와 같이 안·보정 회차마다 재사용
                        res = restyle(snap, sel, renderer=renderer)
                    rec = record_from_results(
                        s["id"],
                        name,
                        sel,
                        snap,
                        res.variants,
                        time.monotonic() - t0,
                        plan=res.plan,
                        before=res.diagnosis,
                    )
                    rec["timed_out"], rec["skipped"], rec["timings"] = res.timed_out, res.skipped, res.timings
                except Exception as e:  # noqa: BLE001
                    rec = {"site": s["id"], "condition": name, "error": repr(e)}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print(s["id"], name, "오류" if rec.get("error") else "완료", file=sys.stderr)
    return out


def load_runs(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--only", nargs="*")
    r.add_argument("--version", default="baseline", help="결과 파일 이름 (프롬프트 버전)")
    s = sub.add_parser("score")
    s.add_argument("files", nargs="+", type=Path, help="첫 파일이 기준선")
    args = ap.parse_args()
    if args.cmd == "run":
        print(run(args.only, args.version))
    else:
        print(report({p.stem: load_runs(p) for p in args.files}))


if __name__ == "__main__":
    main()
