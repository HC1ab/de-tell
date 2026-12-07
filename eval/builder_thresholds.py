"""빌더별 기준점과 통합 기준점 (#23, #47).

빌더마다 'AI 티'가 다르다(#108·#109). 그래서 사용자 수 상위 3개 빌더(Gamma 1억+, Replit 5천만+, Lovable 약 800만)마다
'그 빌더의 AI 티' 신호 묶음(프로필)과 AI 판정 기준점을 따로 정하고, 빌더를 모를 때 쓸 통합 기준점도 정한다.

    python eval/signal_eval.py predict --all            # 예비 사이트까지 예측 (빌더별 표본을 늘리려고)
    python eval/builder_thresholds.py                    # 보고서 (마크다운)
    python eval/builder_thresholds.py --write            # config/builder_profiles.yaml 생성

방법
- 비교 대상은 항상 디자이너 사이트 30개
- 프로필: 그 빌더의 출현율 − 디자이너 출현율 ≥ MIN_GAP(20%p)인 신호. 출현 = 강도 > MIN_S(0.1)
- 프로필 점수: diagnose()와 같은 식 Σ(배점 × 강도) / Σ배점 × 100. 배점은 signals.yaml(PRD 6.1절), 후보는 CAND_WEIGHT
- 기준점: 점수 ≥ 기준점이면 AI. 이웃한 점수의 중간값 중 'AI 재현율 − 디자이너 오탐률'이 최대인 값
  (F1은 AI 표본이 많을수록 '전부 AI'가 유리해져서 쓰지 않는다. 비교 지표도 균형 정확도)
- 성능: 5겹 교차검증. **프로필 선택과 기준점 모두 학습 폴드에서만** 정하고 시험 폴드로 잰다 (표본이 작아 과적합 방지)
- 표에 적는 최종 프로필·기준점은 전체 데이터로 다시 정한 값 (배포용). 성능 숫자는 교차검증 값
- 라벨 없이 집단(AI·디자이너)만 쓴다. 테스트 사이트 20개(#5)는 넣지 않는다 (PRD 14.9절)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from signal_eval import PRED, ROOT, SIGNALS, _read, _sites, f1, precision_recall  # noqa: E402

BUILDERS = ["gamma", "replit", "lovable"]  # 사용자 수 순
USERS = {"gamma": "1억+ (2026-10)", "replit": "5천만+ (2026-03)", "lovable": "약 800만 (2025-11)"}
# 판정 후보 특징. C09~C15는 11/30 재측정에서 넣어도 판정이 오르지 않아 출현율만 signal_eval.py로 잰다
# (C14는 11/26엔 +0.01이었지만, S12를 고친 뒤(#127)엔 S12와 겹쳐 효과가 없어졌다)
CANDS = [f"C{i:02d}" for i in range(1, 9)]
CAND_WEIGHT = {"C07": 5}  # 후보 기본 3(P2). C07은 #109에서 효과가 가장 커서 P1 가운데값
MIN_GAP = 0.2
MIN_S = 0.1
K = 5


def load_cfg() -> dict:
    import yaml

    return yaml.safe_load((ROOT / "config" / "signals.yaml").read_text(encoding="utf-8"))


def weights(cfg: dict) -> dict[str, float]:
    w = {s: float(cfg["signals"][s]["weight"]) for s in SIGNALS}
    w |= {c: float(CAND_WEIGHT.get(c, 3)) for c in CANDS}
    return w


def builder_of(site: dict) -> str:
    if site["group"] == "designer":
        return "designer"
    b = site["builder"].split("(")[0]
    return b if b in BUILDERS else "other"


def rate(rows: list[dict], s: str) -> float:
    return sum(float(r.get(s) or 0) > MIN_S for r in rows) / len(rows) if rows else 0.0


def select(ai_rows: list[dict], de_rows: list[dict], feats: list[str]) -> list[str]:
    return [s for s in feats if rate(ai_rows, s) - rate(de_rows, s) >= MIN_GAP]


def score(row: dict, profile: list[str], w: dict[str, float]) -> float:
    if not profile:
        return 0.0
    return sum(w[s] * float(row.get(s) or 0) for s in profile) / sum(w[s] for s in profile) * 100


def folds(labels: list[int], k: int = K) -> list[int]:
    out = [0] * len(labels)
    for lab in (0, 1):
        for j, i in enumerate(i for i, x in enumerate(labels) if x == lab):
            out[i] = j % k
    return out


def cv(
    rows: list[dict], labels: list[int], w: dict, feats: list[str], fixed: list[str] | None = None
) -> dict:
    """fixed가 없으면 학습 폴드에서 프로필을 고른다. 반환: f1·정밀도·재현율·디자이너 오탐률·폴드별 프로필."""
    fold = folds(labels)
    pred = [0] * len(rows)
    profiles = []
    for f in range(K):
        tr = [i for i in range(len(rows)) if fold[i] != f]
        prof = (
            fixed
            if fixed is not None
            else select([rows[i] for i in tr if labels[i]], [rows[i] for i in tr if not labels[i]], feats)
        )
        profiles.append(prof)
        th = balanced_threshold([score(rows[i], prof, w) for i in tr], [labels[i] for i in tr])
        for i in range(len(rows)):
            if fold[i] == f:
                pred[i] = int(score(rows[i], prof, w) >= th)
    p, r, _ = precision_recall(labels, pred)
    de = [q for q, lab in zip(pred, labels, strict=True) if not lab]
    return {
        "f1": f1(labels, pred),
        "precision": p,
        "recall": r,
        "fpr": sum(de) / len(de),
        "profiles": profiles,
    }


def balanced_threshold(scores: list[float], labels: list[int]) -> float:
    """AI 재현율 − 디자이너 오탐률(Youden J)이 가장 큰 기준점. 같으면 높은 쪽(오탐을 줄이는 쪽).

    F1은 AI 표본이 많을수록 '전부 AI'가 유리해져서(지금 AI 50 : 디자이너 28) 집단 크기에 흔들리지 않는 기준을 쓴다.
    """
    vals = sorted(set(scores))
    cands = vals[:1] + [(a + b) / 2 for a, b in zip(vals, vals[1:], strict=False)]
    pos = sum(labels) or 1
    neg = (len(labels) - sum(labels)) or 1

    def j(th):
        tp = sum(1 for s, lab in zip(scores, labels, strict=True) if lab and s >= th)
        fp = sum(1 for s, lab in zip(scores, labels, strict=True) if not lab and s >= th)
        return (tp / pos - fp / neg, th)

    return max(cands, key=j) if cands else 0.0


def fit(rows: list[dict], labels: list[int], w: dict, profile: list[str]) -> float:
    return balanced_threshold([score(r, profile, w) for r in rows], labels)


def data() -> tuple[dict[str, list[dict]], dict]:
    sites = {s["id"]: s for s in _sites(include_reserve=True)}
    by: dict[str, list[dict]] = {}
    for r in _read(PRED):
        if r["error"] or r["site_id"] not in sites:
            continue
        by.setdefault(builder_of(sites[r["site_id"]]), []).append(r)
    return by, load_cfg()


def analyze(by: dict[str, list[dict]], cfg: dict) -> dict:
    w = weights(cfg)
    feats = [s for s in SIGNALS + CANDS if any(s in r for rows in by.values() for r in rows)]
    de = by.get("designer", [])
    out: dict = {"builders": {}, "unified": {}}
    for b in BUILDERS:
        ai = by.get(b, [])
        if len(ai) < 3:
            continue
        rows, labels = ai + de, [1] * len(ai) + [0] * len(de)
        res = cv(rows, labels, w, feats)
        prof = select(ai, de, feats)
        out["builders"][b] = {
            "n": len(ai),
            "cv": res,
            "profile": prof,
            "threshold": fit(rows, labels, w, prof),
            "rates": {s: (rate(ai, s), rate(de, s)) for s in prof},
            "stable": [s for s in prof if all(s in p for p in res["profiles"])],
        }
    all_ai = [r for k, v in by.items() if k != "designer" for r in v]
    rows, labels = all_ai + de, [1] * len(all_ai) + [0] * len(de)
    options = {
        "지금 신호 그대로 (S01~S17)": SIGNALS,
        "S01~S17 + C07": SIGNALS + ["C07"],
        "S01~S17 + C07 + C05": SIGNALS + ["C07", "C05"],
        "데이터로 고른 프로필": None,
    }
    for name, fixed in options.items():
        res = cv(rows, labels, w, feats, fixed=fixed)
        prof = fixed if fixed is not None else select(all_ai, de, feats)
        out["unified"][name] = {"cv": res, "profile": prof, "threshold": fit(rows, labels, w, prof)}
    best = max(out["unified"], key=lambda k: bacc(out["unified"][k]["cv"]))
    out["best_unified"] = best
    out["routed"] = routed_cv(by, w, feats, out["unified"][best]["profile"])
    out["nearest"] = nearest_cv(by, feats)
    groups = [g for g in BUILDERS if len(by.get(g, [])) >= 3] + ["designer"]
    all_rows = [(r, g) for g in groups for r in by.get(g, [])] + [(r, "other") for r in by.get("other", [])]
    out["centroids"] = fit_centroids(all_rows, groups, nearest_feats(all_rows, groups, feats))
    out["n"] = {k: len(v) for k, v in by.items()}
    return out


def routed_cv(by: dict, w: dict, feats: list[str], unified_profile: list[str]) -> dict:
    """빌더를 알면 그 빌더 프로필·기준점, 모르면(디자이너 포함) 통합 기준점으로 판정했을 때. 프로필·기준점은 학습 폴드에서."""
    de = by.get("designer", [])
    known = {b: by.get(b, []) for b in BUILDERS}
    other = by.get("other", [])
    rows = (
        [(r, b, 1) for b, v in known.items() for r in v]
        + [(r, "other", 1) for r in other]
        + [(r, None, 0) for r in de]
    )
    labels = [lab for _, _, lab in rows]
    fold = folds(labels)
    pred = [0] * len(rows)
    for f in range(K):
        tr = [i for i in range(len(rows)) if fold[i] != f]
        tr_de = [rows[i][0] for i in tr if rows[i][1] is None]
        uni_th = balanced_threshold(
            [score(rows[i][0], unified_profile, w) for i in tr], [labels[i] for i in tr]
        )
        rules = {}
        for b in BUILDERS:
            tb = [rows[i][0] for i in tr if rows[i][1] == b]
            if len(tb) < 3:
                continue
            prof = select(tb, tr_de, feats)
            th = balanced_threshold([score(r, prof, w) for r in tb + tr_de], [1] * len(tb) + [0] * len(tr_de))
            rules[b] = (prof, th)
        for i in range(len(rows)):
            if fold[i] != f:
                continue
            r, b, _ = rows[i]
            prof, th = rules.get(b, (unified_profile, uni_th))
            pred[i] = int(score(r, prof, w) >= th)
    p, rc, _ = precision_recall(labels, pred)
    de_pred = [q for q, lab in zip(pred, labels, strict=True) if not lab]
    return {"f1": f1(labels, pred), "precision": p, "recall": rc, "fpr": sum(de_pred) / len(de_pred)}


def fit_centroids(rows: list[tuple[dict, str]], groups: list[str], feats: list[str]) -> dict:
    """(예측 행, 집단) 목록 → 표준화 값(신호별 평균·표준편차)과 집단별 중심. 워커의 판정(worker.verdict)도 같은 식을 쓴다."""
    vals = {s: [float(r.get(s) or 0) for r, _ in rows] for s in feats}
    mean = {s: sum(v) / len(v) for s, v in vals.items()}
    sd = {s: (sum((x - mean[s]) ** 2 for x in v) / len(v)) ** 0.5 or 1.0 for s, v in vals.items()}
    model = {"features": feats, "mean": mean, "sd": sd, "centroids": {}}
    for g in groups:
        vs = [_z(model, r) for r, gg in rows if gg == g]
        if vs:
            model["centroids"][g] = [sum(c) / len(vs) for c in zip(*vs, strict=True)]
    return model


def _z(model: dict, row: dict) -> list[float]:
    return [(float(row.get(s) or 0) - model["mean"][s]) / model["sd"][s] for s in model["features"]]


def nearest(model: dict, row: dict) -> tuple[str, dict[str, float]]:
    """가장 가까운 집단과 집단별 거리 (표준화한 강도 벡터의 유클리드 거리)."""
    v = _z(model, row)
    dist = {
        g: sum((a - b) ** 2 for a, b in zip(v, c, strict=True)) ** 0.5 for g, c in model["centroids"].items()
    }
    return min(dist, key=dist.get), dist


def nearest_feats(rows: list[tuple[dict, str]], groups: list[str], feats: list[str]) -> list[str]:
    """거리에 쓸 특징: 어느 빌더든 디자이너보다 출현율이 MIN_GAP 이상 높은 것만.

    AI·디자이너 차이가 없는 신호까지 넣으면 거리가 잡음에 묻힌다 (11/30: 전부 0.83 → 고르면 0.88, Replit 식별 38% → 75%).
    """
    de = [r for r, g in rows if g == "designer"]
    keep = {s for g in groups[:-1] for s in select([r for r, gg in rows if gg == g], de, feats)}
    # 고른 게 없으면(아주 작은 폴드) 거리가 전부 0이 돼 첫 집단으로 몰리므로 전체 특징으로 되돌린다
    return [s for s in feats if s in keep] or feats


def nearest_cv(by: dict, feats: list[str]) -> dict:
    """빌더 2~3개와 디자이너를 기준점(중심)으로 두고, 사이트를 가장 가까운 쪽으로 보낸다. 가장 가까운 게 AI 빌더면 AI.

    - 중심: 학습 폴드에서 그 집단의 신호 강도 평균 (신호마다 학습 폴드 평균·표준편차로 표준화)
    - 거리: 표준화한 강도 벡터의 유클리드 거리
    - 빌더 이름을 몰라도 되고(지문 불필요), 어느 빌더 같은지도 함께 나온다
    """
    groups = [g for g in BUILDERS if len(by.get(g, [])) >= 3] + ["designer"]
    rows = [(r, g) for g in groups for r in by.get(g, [])] + [(r, "other") for r in by.get("other", [])]
    labels = [int(g != "designer") for _, g in rows]
    fold = folds(labels)
    pred, guess = [0] * len(rows), [""] * len(rows)
    for f in range(K):
        tr = [i for i in range(len(rows)) if fold[i] != f]
        trr = [rows[i] for i in tr]
        model = fit_centroids(trr, groups, nearest_feats(trr, groups, feats))  # 특징도 학습 폴드에서만 고른다
        for i in range(len(rows)):
            if fold[i] != f:
                continue
            near = nearest(model, rows[i][0])[0]
            pred[i], guess[i] = int(near != "designer"), near
    p, rc, _ = precision_recall(labels, pred)
    de_pred = [q for q, lab in zip(pred, labels, strict=True) if not lab]
    per = {}
    for g in groups[:-1]:
        idx = [i for i, (_, gg) in enumerate(rows) if gg == g]
        per[g] = {
            "recall": sum(pred[i] for i in idx) / len(idx),
            "same_builder": sum(guess[i] == g for i in idx) / len(idx),
        }
    return {
        "f1": f1(labels, pred),
        "precision": p,
        "recall": rc,
        "fpr": sum(de_pred) / len(de_pred),
        "per": per,
    }


def bacc(c: dict) -> float:
    """균형 정확도 = (AI 재현율 + 디자이너를 디자이너로 본 비율) / 2. 집단 크기에 흔들리지 않는다."""
    return ((c["recall"] or 0) + 1 - c["fpr"]) / 2


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{x:.2f}"


def report(a: dict, cfg: dict) -> str:
    names = {s: cfg["signals"][s]["name"] for s in SIGNALS} | {
        c: cfg.get("candidates", {}).get(c, {}).get("name", c) for c in CANDS
    }
    n = a["n"]
    L = [
        "# 빌더별 기준점과 통합 기준점\n",
        f"표본: Gamma {n.get('gamma', 0)}, Replit {n.get('replit', 0)}, Lovable {n.get('lovable', 0)}, "
        f"그 밖 AI {n.get('other', 0)}, 디자이너 {n.get('designer', 0)} (예비 포함). 성능은 5겹 교차검증.\n",
        "## 요약\n",
        "| 기준 | 대상 | 균형 정확도 | AI 재현율 | 디자이너 오탐률 | 정밀도 | F1 | 기준점 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for b, v in a["builders"].items():
        c = v["cv"]
        L.append(
            f"| **{b}** 전용 | {b} vs 디자이너 | **{bacc(c):.2f}** | {_pct(c['recall'])} | {c['fpr']:.2f} | "
            f"{_pct(c['precision'])} | {c['f1']:.2f} | **{v['threshold']:.1f}점** |"
        )
    u = a["unified"][a["best_unified"]]
    c = u["cv"]
    L.append(
        f"| **통합** ({a['best_unified']}) | 모든 AI vs 디자이너 | **{bacc(c):.2f}** | {_pct(c['recall'])} | "
        f"{c['fpr']:.2f} | {_pct(c['precision'])} | {c['f1']:.2f} | **{u['threshold']:.1f}점** |"
    )
    r = a["routed"]
    L.append(
        f"| 빌더 인식 + 통합 | 빌더를 알면 전용, 모르면 통합 | **{bacc(r):.2f}** | {_pct(r['recall'])} | "
        f"{r['fpr']:.2f} | {_pct(r['precision'])} | {r['f1']:.2f} | 빌더별 |"
    )
    nr = a["nearest"]
    L.append(
        f"| 가장 가까운 기준점 | 빌더 중심 {len(nr['per'])}개 + 디자이너 중심 | **{bacc(nr):.2f}** | "
        f"{_pct(nr['recall'])} | {nr['fpr']:.2f} | {_pct(nr['precision'])} | {nr['f1']:.2f} | 거리 비교 |"
    )
    L += [
        "\n### 가장 가까운 기준점 방식: 빌더별\n",
        "| 빌더 | AI로 잡은 비율 | 자기 빌더 쪽으로 간 비율 |",
        "| --- | --- | --- |",
    ]
    L += [f"| {g} | {v['recall']:.0%} | {v['same_builder']:.0%} |" for g, v in nr["per"].items()]
    for b, v in a["builders"].items():
        L += [
            f"\n## {b} 전용 기준점: {v['threshold']:.1f}점 (사용자 {USERS[b]}, 표본 {v['n']})\n",
            "| 프로필 신호 | 이 빌더 | 디자이너 | 차이 | 배점 | 폴드 간 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        w = weights(cfg)
        for s in v["profile"]:
            ra, rd = v["rates"][s]
            L.append(
                f"| {s} {names[s]} | {ra:.0%} | {rd:.0%} | +{(ra - rd) * 100:.0f}%p | {w[s]:g} | "
                f"{'항상 선택' if s in v['stable'] else '흔들림'} |"
            )
    L += [
        "\n## 통합 기준점 후보\n",
        "| 구성 | 균형 정확도 | AI 재현율 | 디자이너 오탐률 | 기준점 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, v in a["unified"].items():
        mark = " ✅" if name == a["best_unified"] else ""
        c = v["cv"]
        L.append(
            f"| {name}{mark} | {bacc(c):.2f} | {_pct(c['recall'])} | {c['fpr']:.2f} | {v['threshold']:.1f} |"
        )
    L.append(f"\n데이터로 고른 통합 프로필: {', '.join(a['unified']['데이터로 고른 프로필']['profile'])}")
    return "\n".join(L) + "\n"


def write_yaml(a: dict, path: Path) -> None:
    import yaml

    doc = {
        "_note": "eval/builder_thresholds.py --write 로 생성. 손으로 고치지 않는다. 진단 판정은 worker/verdict.py가 읽는다",
        "method": {"min_gap": MIN_GAP, "min_strength": MIN_S, "folds": K},
        "builders": {
            b: {
                "users": USERS[b],
                "n": v["n"],
                "threshold": round(v["threshold"], 2),
                "profile": v["profile"],
                "weights": {s: weights(load_cfg())[s] for s in v["profile"]},
                "cv_f1": round(v["cv"]["f1"], 2),
                "designer_fpr": round(v["cv"]["fpr"], 2),
            }
            for b, v in a["builders"].items()
        },
        "unified": {
            "config": a["best_unified"],
            "threshold": round(a["unified"][a["best_unified"]]["threshold"], 2),
            "profile": a["unified"][a["best_unified"]]["profile"],
            "cv_f1": round(a["unified"][a["best_unified"]]["cv"]["f1"], 2),
            "designer_fpr": round(a["unified"][a["best_unified"]]["cv"]["fpr"], 2),
        },
        # 가장 가까운 기준점 판정 (기본 판정, #110). 전체 데이터로 다시 맞춘 값
        "nearest": {
            "features": a["centroids"]["features"],
            "mean": {k: round(v, 5) for k, v in a["centroids"]["mean"].items()},
            "sd": {k: round(v, 5) for k, v in a["centroids"]["sd"].items()},
            "centroids": {g: [round(x, 4) for x in c] for g, c in a["centroids"]["centroids"].items()},
            "cv_balanced_accuracy": round(bacc(a["nearest"]), 2),
            "designer_fpr": round(a["nearest"]["fpr"], 2),
        },
    }
    path.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true", help="config/builder_profiles.yaml 생성")
    a = ap.parse_args()
    by, cfg = data()
    res = analyze(by, cfg)
    print(report(res, cfg))
    if a.write:
        write_yaml(res, ROOT / "config" / "builder_profiles.yaml")


if __name__ == "__main__":
    main()
