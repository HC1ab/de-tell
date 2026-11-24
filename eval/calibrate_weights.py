"""배점 재보정 제안과 5겹 교차검증 (#47, PRD 6.3·6.4절).

    python eval/signal_eval.py predict      # 먼저 예측값 (data/eval/predictions.csv)
    python eval/calibrate_weights.py        # 지금 배점 vs 제안 배점, 교차검증 F1 비교 (마크다운)

규칙 (PRD 6.3절)
- 배점은 등급 범위 안에서만: P0 8~10, P1 4~6, P2 3
- 신호별 출현율 차이(AI − 디자이너)가 클수록 범위 위쪽. 차이가 FULL_GAP 이상이면 최댓값, 0 이하면 최솟값
- 양쪽 모두 출현율 0이면(아직 stub인 검사기 등) 판단할 근거가 없어 지금 배점을 그대로 둔다
- 60개 표본에 17개 신호라 과적합 위험이 크다. 그래서 **배점과 임계값을 학습 폴드에서만 정하고** 시험 폴드로 F1을 잰다

집단(AI·디자이너)만 쓰므로 라벨 없이 돈다. 라벨이 들어오면 신호별 정밀도(signal_eval.py score)와 함께 보고 적용 여부를 정한다.
제안을 signals.yaml에 바로 쓰지 않는다 (배점 합 100·묶음별 합이 바뀌므로 PRD 6.1절 표와 test_config_matches_prd도 함께 고쳐야 함).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from signal_eval import PRED, ROOT, SIGNALS, _read, _sites, best_threshold, f1  # noqa: E402

GRADE_RANGE = {"P0": (8, 10), "P1": (4, 6), "P2": (3, 3)}
FULL_GAP = 0.5  # 출현율 차이 50%p면 범위 최댓값


def load_cfg() -> dict:
    import yaml

    return yaml.safe_load((ROOT / "config" / "signals.yaml").read_text(encoding="utf-8"))


def rates(
    rows: list[dict], ai: list[bool], min_strength: float, sigs=SIGNALS
) -> dict[str, tuple[float, float]]:
    """신호별 (AI 출현율, 디자이너 출현율)."""
    out = {}
    for s in sigs:
        hit = [float(r[s] or 0) > min_strength for r in rows]
        a = [h for h, x in zip(hit, ai, strict=True) if x]
        d = [h for h, x in zip(hit, ai, strict=True) if not x]
        out[s] = (sum(a) / len(a) if a else 0.0, sum(d) / len(d) if d else 0.0)
    return out


def propose(rows: list[dict], ai: list[bool], cfg: dict) -> dict[str, int]:
    min_s = cfg["pattern_levels"].get("min_strength", 0)
    out = {}
    for s, (ra, rd) in rates(rows, ai, min_s, list(cfg["signals"])).items():
        spec = cfg["signals"][s]
        lo, hi = GRADE_RANGE[spec["grade"]]
        if ra == 0 and rd == 0:
            out[s] = int(spec["weight"])
            continue
        t = min(1.0, max(0.0, (ra - rd) / FULL_GAP))
        out[s] = round(lo + (hi - lo) * t)
    return out


def total(row: dict, weights: dict[str, float]) -> float:
    """diagnose()와 같은 계산: Σ(배점 × 강도) / Σ배점 × 100."""
    return sum(w * float(row.get(s) or 0) for s, w in weights.items()) / sum(weights.values()) * 100


def folds(ai: list[bool], k: int) -> list[int]:
    """집단별로 번갈아 나눈다 (signal_eval.cv_f1과 같은 방식)."""
    out = [0] * len(ai)
    for label in (False, True):
        for j, i in enumerate(i for i, x in enumerate(ai) if x == label):
            out[i] = j % k
    return out


def nested_cv(rows: list[dict], ai: list[bool], cfg: dict, k: int = 5, fixed: dict | None = None):
    """fixed가 없으면 학습 폴드마다 배점을 새로 제안한다. 반환: (F1, 폴드별 배점)."""
    fold = folds(ai, k)
    truth = [int(x) for x in ai]
    pred = [0] * len(rows)
    used = []
    for f in range(k):
        tr = [i for i in range(len(rows)) if fold[i] != f]
        w = fixed or propose([rows[i] for i in tr], [ai[i] for i in tr], cfg)
        used.append(w)
        th = best_threshold([total(rows[i], w) for i in tr], [truth[i] for i in tr])
        for i in range(len(rows)):
            if fold[i] == f:
                pred[i] = int(total(rows[i], w) >= th)
    return f1(truth, pred), used


def report(rows: list[dict], cfg: dict) -> str:
    ai = [r["group"] == "ai" for r in rows]
    current = {s: float(cfg["signals"][s]["weight"]) for s in SIGNALS}
    proposed = propose(rows, ai, cfg)
    f_now, _ = nested_cv(rows, ai, cfg, fixed=current)
    f_new, per_fold = nested_cv(rows, ai, cfg)
    r = rates(rows, ai, cfg["pattern_levels"].get("min_strength", 0))
    stable = {s: len({w[s] for w in per_fold}) == 1 for s in SIGNALS}

    lines = [
        "# 배점 재보정 제안 (#47)\n",
        f"사이트 {len(rows)}개 (AI {sum(ai)}, 디자이너 {len(ai) - sum(ai)}). 집단 기준, 라벨 미사용.\n",
        "## 교차검증 F1 (배점·임계값은 학습 폴드에서만)\n",
        "| 배점 | 5겹 F1 |\n| --- | --- |",
        f"| 지금 (signals.yaml) | {f_now:.2f} |",
        f"| 제안 (폴드마다 다시 제안) | {f_new:.2f} |\n",
        "## 신호별\n",
        "| 신호 | 등급 | AI | 디자이너 | 지금 | 제안 | 폴드 간 일치 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for s in SIGNALS:
        g = cfg["signals"][s]["grade"]
        mark = "" if proposed[s] == int(current[s]) else " ←"
        lines.append(
            f"| {s} | {g} | {r[s][0]:.0%} | {r[s][1]:.0%} | {int(current[s])} | {proposed[s]}{mark} | "
            f"{'✓' if stable[s] else '흔들림'} |"
        )
    groups = {}
    for s in SIGNALS:
        groups.setdefault(cfg["signals"][s]["group"], []).append(proposed[s])
    lines.append(
        f"\n제안 배점 합 {sum(proposed.values())} "
        f"(없앨 수 있음 {sum(groups.get('removable', []))}, 완화만 {sum(groups.get('mitigate', []))}, "
        f"제안만 {sum(groups.get('suggest', []))}). 점수는 배점 합으로 나눠 100점으로 환산되므로 합이 100이 아니어도 계산은 된다."
    )
    return "\n".join(lines) + "\n"


def with_promoted(cfg: dict, promote: list[str]) -> dict:
    """후보 신호를 정식 신호처럼 넣은 설정. promote = ["C04=P1", "C05=P2"]. 배점은 등급 범위 가운데."""
    cfg = {**cfg, "signals": dict(cfg["signals"])}
    for item in promote:
        cid, grade = item.split("=")
        lo, hi = GRADE_RANGE[grade]
        cfg["signals"][cid] = {"grade": grade, "weight": (lo + hi) // 2, "group": "removable"}
    return cfg


def promotion_table(rows: list[dict], cfg: dict, options: list[list[str]]) -> str:
    ai = [r["group"] == "ai" for r in rows]
    lines = ["## 후보 신호 승격 시뮬레이션 (지금 배점 + 후보)\n", "| 넣은 후보 | 5겹 F1 |", "| --- | --- |"]
    for promote in options:
        c = with_promoted(cfg, promote)
        fixed = {s: float(spec["weight"]) for s, spec in c["signals"].items()}
        f, _ = nested_cv(rows, ai, c, fixed=fixed)
        lines.append(f"| {', '.join(promote) or '없음 (지금)'} | {f:.2f} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--promote", nargs="*", default=[], help="승격해 볼 후보. 예: C04=P1 C05=P2")
    a = ap.parse_args()
    current = {s["id"] for s in _sites()}
    rows = [r for r in _read(PRED) if not r["error"] and r["site_id"] in current]
    cfg = load_cfg()
    print(report(rows, cfg))
    if a.promote:
        opts = [[], *([p] for p in a.promote), a.promote]
        print(promotion_table(rows, cfg, opts))


if __name__ == "__main__":
    main()
