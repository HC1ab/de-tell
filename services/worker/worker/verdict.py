"""'AI 같다' 판정: 가장 가까운 기준점 방식 (#110).

진단 결과(신호 강도)와 후보 신호 강도를 config/builder_profiles.yaml의 기준점(빌더 3 + 디자이너)과 비교한다.
- 표준화(신호별 평균·표준편차)와 거리 계산은 eval/builder_thresholds.py의 fit_centroids·nearest와 같은 식
- 주소·배지로 빌더를 알면 그 빌더 전용 프로필 점수와 기준점을 설명용으로 붙인다
- 기준점 파일이 없거나 'nearest' 절이 없으면 판정하지 않는다 (None)
"""

from __future__ import annotations

from functools import cache
from pathlib import Path
from urllib.parse import urlparse

from common.settings import get_settings
from worker.collector.schema import StyleTree
from worker.contracts.diagnosis import Diagnosis, SignalResult, Verdict
from worker.signals.base import load_config

PRESENT = 0.1  # 신호가 '있다'고 보는 강도 (pattern_levels.min_strength와 같게)

# 빌더가 남기는 흔적. 스타일 패치로 없어지지 않아 신호로는 쓰지 않고, 빌더 확인에만 쓴다 (#109)
_HOSTS = {".lovable.app": "lovable", ".gamma.site": "gamma", ".replit.app": "replit"}
_BADGES = {"made with gamma": "gamma", "edit with lovable": "lovable"}


@cache
def load_profiles(path: Path | None = None) -> dict | None:
    import yaml

    p = path or get_settings().config_dir / "builder_profiles.yaml"
    if not p.exists():
        return None
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    return doc if doc and doc.get("nearest") else None


def detect_builder(tree: StyleTree) -> str | None:
    host = urlparse(tree.page.final_url or tree.page.url).hostname or ""
    for suffix, name in _HOSTS.items():
        if host.endswith(suffix):
            return name
    for n in tree.nodes:
        t = n.text.strip().lower()
        if t and len(t) <= 40:
            for badge, name in _BADGES.items():
                if badge in t:
                    return name
    return None


def nearest(model: dict, row: dict[str, float]) -> tuple[str, dict[str, float]]:
    z = [(row.get(s, 0.0) - model["mean"][s]) / (model["sd"][s] or 1.0) for s in model["features"]]
    dist = {
        g: sum((a - b) ** 2 for a, b in zip(z, c, strict=True)) ** 0.5 for g, c in model["centroids"].items()
    }
    return min(dist, key=dist.get), dist


def judge(
    diagnosis: Diagnosis, candidates: dict[str, SignalResult], tree: StyleTree, profiles: dict | None = None
) -> Verdict | None:
    prof = profiles if profiles is not None else load_profiles()
    if not prof:
        return None
    row = {s.id: s.strength for s in diagnosis.signals} | {c: r.strength for c, r in candidates.items()}
    near, dist = nearest(prof["nearest"], row)
    builders = prof.get("builders", {})
    evidence = [s for s in builders.get(near, {}).get("profile", []) if row.get(s, 0.0) > PRESENT]

    cfg = load_config()
    names = {i: v["name"] for k in ("signals", "candidates") for i, v in cfg.get(k, {}).items()}
    detected = detect_builder(tree)
    score = threshold = None
    if detected in builders:
        b = builders[detected]
        w = b["weights"]
        score = round(sum(w[s] * row.get(s, 0.0) for s in b["profile"]) / sum(w.values()) * 100, 1)
        threshold = b["threshold"]

    return Verdict(
        looks_ai=near != "designer" or detected is not None,  # 빌더가 확인되면 신호가 약해도 AI 쪽
        nearest=near,
        distances={g: round(d, 2) for g, d in dist.items()},
        evidence=evidence,
        evidence_names=[names.get(e, e) for e in evidence],
        detected_builder=detected,
        builder_score=score,
        builder_threshold=threshold,
        candidates={c: round(r.strength, 3) for c, r in candidates.items()},
    )
