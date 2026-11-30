"""신호 판정 정밀도·재현율, AI·사람 구분 F1, 한글 기본 글꼴 판단 (#23, PRD 6.3·6.4절).

    # 1) 60개 사이트를 수집·진단해 예측값 저장 (네트워크, 사이트당 10~20초)
    python eval/signal_eval.py predict                 # → data/eval/predictions.csv
    python eval/signal_eval.py predict --only ai01 de05

    # 2) 라벨(datasets/labels/*.csv)과 비교해 보고서
    python eval/signal_eval.py score                   # → 표준 출력 (마크다운)

- 정답은 assignment.csv의 1차 담당자 라벨. 교차 라벨(second_labeler)은 일치도(코헨 카파)에만 쓴다
- 예측 '해당' = 강도 > --min-strength (기본 0)
- AI·사람 구분: 총점 임계값을 5겹 교차검증으로 고른다 (학습 폴드에서 F1 최대 임계값 → 시험 폴드에 적용)
- 테스트 사이트 20개(#5)는 이 스크립트에 넣지 않는다 (PRD 14.9절)
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITES = ROOT / "datasets" / "korean_sites.csv"
LABELS = ROOT / "datasets" / "labels"
PRED = ROOT / "data" / "eval" / "predictions.csv"
SIGNALS = [f"S{i:02d}" for i in range(1, 18)]
CANDS = [f"C{i:02d}" for i in range(1, 16)]  # 후보 신호 (점수 미포함, signals.yaml candidates 절)
EVAL_TIMEOUT_S = 120  # 서비스는 60초(FR-01)지만 평가는 무거운 디자이너 사이트도 받으려고 늘린다
KOREAN_DEFAULT_FONTS = {
    "pretendard",
    "pretendard variable",
    "noto sans kr",
    "noto sans cjk kr",
    "source han sans kr",
}

# ── 지표 (순수 함수) ──


def precision_recall(truth: list[int], pred: list[int]) -> tuple[float | None, float | None, dict]:
    tp = sum(1 for t, p in zip(truth, pred, strict=True) if t and p)
    fp = sum(1 for t, p in zip(truth, pred, strict=True) if not t and p)
    fn = sum(1 for t, p in zip(truth, pred, strict=True) if t and not p)
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    return prec, rec, {"tp": tp, "fp": fp, "fn": fn}


def f1(truth: list[int], pred: list[int]) -> float:
    p, r, _ = precision_recall(truth, pred)
    return 2 * p * r / (p + r) if p and r else 0.0


def cohen_kappa(a: list[int], b: list[int]) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(1 for x, y in zip(a, b, strict=True) if x == y) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def best_threshold(scores: list[float], truth: list[int]) -> float:
    """점수 ≥ 임계값을 AI로 볼 때 F1이 가장 큰 임계값. 후보는 이웃한 점수의 중간값 (같으면 작은 값)."""
    vals = sorted(set(scores))
    cands = vals[:1] + [(a + b) / 2 for a, b in zip(vals, vals[1:], strict=False)]
    return max(cands, key=lambda th: (f1(truth, [int(s >= th) for s in scores]), -th)) if cands else 0.0


def cv_f1(scores: list[float], truth: list[int], k: int = 5) -> tuple[float, list[float]]:
    """k겹 교차검증 F1. 폴드는 집단별로 번갈아 나눠 AI·디자이너 비율을 맞춘다."""
    folds = [0] * len(truth)
    for label in (0, 1):
        for j, i in enumerate(i for i, t in enumerate(truth) if t == label):
            folds[i] = j % k
    pred = [0] * len(truth)
    ths = []
    for f in range(k):
        train = [i for i in range(len(truth)) if folds[i] != f]
        th = best_threshold([scores[i] for i in train], [truth[i] for i in train])
        ths.append(th)
        for i in range(len(truth)):
            if folds[i] == f:
                pred[i] = int(scores[i] >= th)
    return f1(truth, pred), ths


# ── 입출력 ──


def _read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _sites(include_reserve: bool = False) -> list[dict]:
    return [r for r in _read(SITES) if include_reserve or r["reserve"] == "0"]


def _korean_default_font(tree) -> int:
    from worker.utils.css import first_font

    targets = [n for n in tree.nodes if n.tag in ("body", "h1", "h2", "p") and n.visible]
    fams = {first_font(n.styles.get("font-family", "")).lower() for n in targets}
    return int(bool(fams) and fams <= KOREAN_DEFAULT_FONTS)


def predict(only: list[str], include_reserve: bool = False) -> None:
    from worker.collector.snapshot import CollectError, capture_url
    from worker.signals.base import diagnose
    from worker.signals.candidates import run_candidates

    old = {r["site_id"]: r for r in _read(PRED)} if PRED.exists() else {}
    cols = [
        "site_id",
        "group",
        "total",
        "removable",
        "level",
        "korean_default_font",
        "error",
        *SIGNALS,
        *CANDS,
    ]
    for site in _sites(include_reserve):
        if only and site["id"] not in only:
            continue
        row = {"site_id": site["id"], "group": site["group"], "error": ""}
        try:
            snap = capture_url(site["url"], timeout_s=EVAL_TIMEOUT_S)
            tree = snap.captures["desktop"].tree
            d = diagnose(tree, snap.captures["mobile"].tree)
            row |= {"total": d.total_score, "removable": d.removable_score, "level": d.pattern_level.value}
            row |= {s.id: round(s.strength, 3) for s in d.signals}
            row |= {cid: round(r.strength, 3) for cid, r in run_candidates(tree).items()}
            row["korean_default_font"] = _korean_default_font(tree)
        except CollectError as e:
            row["error"] = e.code
        print(f"{site['id']}: {row.get('total', row['error'])}", file=sys.stderr)
        old[site["id"]] = row
    PRED.parent.mkdir(parents=True, exist_ok=True)
    with open(PRED, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(old.values(), key=lambda r: r["site_id"]))


def _labels() -> tuple[dict[str, dict], list[tuple[dict, dict]]]:
    """1차 라벨 {site_id: row}, 교차 라벨 쌍 [(1차, 2차)]."""
    assign = {r["site_id"]: r for r in _read(LABELS / "assignment.csv")}
    by_person: dict[tuple[str, str], dict] = {}
    for path in sorted(LABELS.glob("*.csv")):
        if path.name.startswith("_") or path.name == "assignment.csv":
            continue
        for r in _read(path):
            by_person[(r["site_id"], r["labeler"])] = r
    primary, pairs = {}, []
    for sid, a in assign.items():
        p = by_person.get((sid, a["labeler"]))
        if p:
            primary[sid] = p
            s = by_person.get((sid, a["second_labeler"])) if a["second_labeler"] else None
            if s:
                pairs.append((p, s))
    return primary, pairs


def _fmt(x: float | None) -> str:
    return "—" if x is None else f"{x:.2f}"


def score(min_strength: float) -> str:
    current = {s["id"] for s in _sites()}  # 예비로 내린 사이트의 예전 예측은 뺀다
    preds = {r["site_id"]: r for r in _read(PRED) if not r["error"] and r["site_id"] in current}
    labels, pairs = _labels()
    ids = sorted(preds)  # 집단(AI·디자이너)만 쓰는 지표는 라벨 없이도 낸다
    labeled = [i for i in ids if i in labels]
    is_ai = {i: preds[i]["group"] == "ai" for i in ids}
    hit = {i: {s: float(preds[i][s] or 0) > min_strength for s in SIGNALS} for i in ids}
    out = [
        f"# 신호 판정 평가\n\n예측 {len(ids)}개, 그중 라벨 있는 사이트 {len(labeled)}개. 해당 = 강도 > {min_strength}\n"
    ]

    ai_ids = [i for i in ids if is_ai[i]]
    de_ids = [i for i in ids if not is_ai[i]]
    out.append("## 신호별 출현율 (예측 기준)\n\n| 신호 | AI | 디자이너 | 차이 |\n| --- | --- | --- | --- |")
    for s in SIGNALS:
        a = sum(hit[i][s] for i in ai_ids) / len(ai_ids) if ai_ids else 0
        d = sum(hit[i][s] for i in de_ids) / len(de_ids) if de_ids else 0
        out.append(f"| {s} | {a:.0%} | {d:.0%} | {(a - d) * 100:+.0f}%p |")

    if ai_ids and de_ids and any(preds[i].get("C01") not in (None, "") for i in ids):
        out.append(
            "\n## 후보 신호 출현율 (점수 미포함, unslop 체크리스트)\n\n"
            "| 후보 | AI | 디자이너 | 차이 | AI 평균 강도 | 디자이너 평균 강도 |\n| --- | --- | --- | --- | --- | --- |"
        )
        for c in CANDS:
            sa = [float(preds[i].get(c) or 0) for i in ai_ids]
            sd = [float(preds[i].get(c) or 0) for i in de_ids]
            a = sum(x > min_strength for x in sa) / len(sa)
            d = sum(x > min_strength for x in sd) / len(sd)
            out.append(
                f"| {c} | {a:.0%} | {d:.0%} | {(a - d) * 100:+.0f}%p | {sum(sa) / len(sa):.2f} | {sum(sd) / len(sd):.2f} |"
            )

    if labeled:
        out.append(
            "\n## 신호별 정밀도·재현율 (라벨 기준, 목표 정밀도 0.9 이상)\n\n"
            "| 신호 | 정밀도 | 재현율 | TP | FP | FN | 라벨 1 |\n| --- | --- | --- | --- | --- | --- | --- |"
        )
        low = []
        for s in SIGNALS:
            truth = [int(labels[i][s] or 0) for i in labeled]
            pred = [int(hit[i][s]) for i in labeled]
            p, r, c = precision_recall(truth, pred)
            out.append(f"| {s} | {_fmt(p)} | {_fmt(r)} | {c['tp']} | {c['fp']} | {c['fn']} | {sum(truth)} |")
            if p is not None and p < 0.9:
                fps = [i for i, t, q in zip(labeled, truth, pred, strict=True) if q and not t]
                low.append(f"- {s} 정밀도 {p:.2f}: 오탐 {', '.join(fps)}")
        if low:
            out.append(
                "\n**정밀도 0.9 미만 (오탐 사례를 보고 signals.yaml 임계값 조정)**\n\n" + "\n".join(low)
            )

    group = [int(is_ai[i]) for i in ids]
    totals = [float(preds[i]["total"]) for i in ids]
    cv, ths = cv_f1(totals, group) if len(set(group)) == 2 else (0.0, [])
    high_fp = sum(preds[i]["level"] == "high" for i in de_ids) / len(de_ids) if de_ids else None
    rows = [
        f"| 총점 5겹 교차검증 F1 | {cv:.2f} | 0.8 이상 |",
        f"| 폴드별 임계값 | {', '.join(f'{t:g}' for t in ths)} | |",
        f"| 평균 총점 AI / 디자이너 | {_mean(totals, group, 1):.1f} / {_mean(totals, group, 0):.1f} | |",
        f"| 디자이너 사이트 '높음' 비율 | {_fmt(high_fp)} | 0.10 이하 |",
    ]
    if labeled:
        agree = sum(int(labels[i]["looks_ai"] or 0) == int(is_ai[i]) for i in labeled) / len(labeled)
        rows.append(f"| 사람 'AI 같다' 라벨과 집단 일치율 | {agree:.2f} | 참고 |")
    out.append(
        "\n## AI·사람 구분 (PRD 6.4절)\n\n| 항목 | 값 | 기준 |\n| --- | --- | --- |\n" + "\n".join(rows)
    )

    src = {i: labels[i] for i in labeled} if labeled else preds
    font_ids = labeled or ids
    ai_rate = _rate(src, [i for i in font_ids if is_ai[i]])
    de_rate = _rate(src, [i for i in font_ids if not is_ai[i]])
    if ai_rate is not None and de_rate is not None:
        diff = (ai_rate - de_rate) * 100
        decision = (
            "S05 목록에 Pretendard·Noto Sans KR 추가"
            if diff >= 20
            else "S05에 넣지 않고 S18(P2·3점, 103점 환산) 신설"
        )
        basis = "사람 라벨" if labeled else "예측(제목·본문 첫 글꼴)"
        out.append(
            f"\n## 한글 기본 글꼴 (PRD 6.3절, {basis} 기준)\n\n"
            f"AI {ai_rate:.0%} − 디자이너 {de_rate:.0%} = **{diff:.0f}%p** → {decision}"
        )

    if pairs:
        out.append("\n## 교차 라벨 일치도 (코헨 카파)\n\n| 신호 | 카파 |\n| --- | --- |")
        for s in [*SIGNALS, "looks_ai"]:
            k = cohen_kappa([int(a[s] or 0) for a, _ in pairs], [int(b[s] or 0) for _, b in pairs])
            out.append(f"| {s} | {_fmt(k)} |")
    return "\n".join(out) + "\n"


def _mean(xs: list[float], group: list[int], g: int) -> float:
    sel = [x for x, y in zip(xs, group, strict=True) if y == g]
    return sum(sel) / len(sel) if sel else 0.0


def _rate(rows: dict, ids: list[str]) -> float | None:
    return sum(int(rows[i]["korean_default_font"] or 0) for i in ids) / len(ids) if ids else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("predict")
    p.add_argument("--only", nargs="*", default=[])
    p.add_argument(
        "--all", action="store_true", help="예비 사이트도 (빌더별 분석용, eval/builder_thresholds.py)"
    )
    s = sub.add_parser("score")
    s.add_argument("--min-strength", type=float, default=0.0)
    a = ap.parse_args()
    if a.cmd == "predict":
        predict(a.only, a.all)
    else:
        print(score(a.min_strength))


if __name__ == "__main__":
    main()
