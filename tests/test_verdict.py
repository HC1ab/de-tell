"""'AI 같다' 판정 — 가장 가까운 기준점 (#110)."""

import importlib.util
import sys
from pathlib import Path

from worker.collector.schema import DESKTOP, BBox, PageInfo, StyleNode, StyleTree
from worker.contracts.diagnosis import (
    Diagnosis,
    FixGroup,
    Grade,
    PatternLevel,
    SignalResult,
    SignalScore,
    Verdict,
)
from worker.verdict import detect_builder, judge, load_profiles, nearest

PROFILES = {
    "builders": {
        "gamma": {"profile": ["C07"], "weights": {"C07": 5.0}, "threshold": 50.0},
        "lovable": {"profile": ["S02"], "weights": {"S02": 10.0}, "threshold": 30.0},
    },
    "nearest": {
        "features": ["S02", "C07"],
        "mean": {"S02": 0.0, "C07": 0.0},
        "sd": {"S02": 1.0, "C07": 1.0},
        "centroids": {"gamma": [0.0, 1.0], "lovable": [1.0, 0.0], "designer": [0.0, 0.0]},
    },
}


def _tree(url="https://example.com", texts=()):
    page = PageInfo(
        url=url, final_url=url, title="", lang="ko", viewport=DESKTOP, doc_width=1, doc_height=1,
        root_vars={}, fonts=[], stylesheets=[],
    )  # fmt: skip
    nodes = [
        StyleNode(
            id=0,
            parent=None,
            depth=0,
            tag="html",
            selector="html",
            bbox=BBox(x=0, y=0, w=1, h=1),
            visible=True,
        )
    ]
    nodes += [
        StyleNode(id=i + 1, parent=0, depth=1, tag="a", selector=f"a{i}", text=t, bbox=BBox(x=0, y=0, w=1, h=1), visible=True)
        for i, t in enumerate(texts)
    ]  # fmt: skip
    return StyleTree(page=page, nodes=nodes)


def _diag(**strengths):
    sig = [
        SignalScore(
            id=s, name=s, area="x", grade=Grade.P1, weight=1, group=FixGroup.REMOVABLE, strength=v, score=v
        )
        for s, v in strengths.items()
    ]
    return Diagnosis(
        total_score=0, removable_score=0, pattern_count=0, pattern_level=PatternLevel.LOW, signals=sig
    )


def test_nearest_builder_and_evidence():
    v = judge(_diag(S02=0.0), {"C07": SignalResult(strength=0.9)}, _tree(), PROFILES)
    assert v.looks_ai and v.nearest == "gamma" and v.evidence == ["C07"]
    assert v.detected_builder is None and v.builder_score is None
    assert v.candidates == {"C07": 0.9}


def test_designer_like_site():
    v = judge(_diag(S02=0.05), {"C07": SignalResult(strength=0.0)}, _tree(), PROFILES)
    assert not v.looks_ai and v.nearest == "designer" and v.evidence == []


def test_detected_builder_adds_its_own_score():
    v = judge(
        _diag(S02=0.0), {"C07": SignalResult(strength=0.8)}, _tree("https://x-1ab.gamma.site/"), PROFILES
    )
    assert v.detected_builder == "gamma" and v.builder_score == 80.0 and v.builder_threshold == 50.0


def test_detect_builder_by_badge_and_host():
    assert detect_builder(_tree("https://merry.replit.app/")) == "replit"
    assert detect_builder(_tree(texts=["Edit with Lovable"])) == "lovable"
    assert detect_builder(_tree(texts=["Made with Gamma"])) == "gamma"
    assert detect_builder(_tree(texts=["회사 소개"])) is None


def test_no_profiles_no_verdict():
    assert judge(_diag(), {}, _tree(), profiles={}) is None


def test_worker_formula_matches_eval_script():
    """worker.verdict.nearest와 eval/builder_thresholds.nearest가 같은 판정을 내야 한다."""
    ev_dir = Path(__file__).resolve().parents[1] / "eval"
    sys.path.insert(0, str(ev_dir))
    spec = importlib.util.spec_from_file_location("builder_thresholds", ev_dir / "builder_thresholds.py")
    bt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bt)
    model = PROFILES["nearest"]
    for row in ({"S02": 0.9, "C07": 0.1}, {"S02": 0.1, "C07": 0.7}, {"S02": 0.0, "C07": 0.0}):
        assert nearest(model, row)[0] == bt.nearest(model, row)[0]


def test_repo_profiles_are_consistent():
    prof = load_profiles()
    assert prof is not None, "config/builder_profiles.yaml이 없거나 nearest 절이 없음"
    m = prof["nearest"]
    assert set(m["centroids"]) >= {"designer", "gamma", "replit", "lovable"}
    assert all(len(c) == len(m["features"]) for c in m["centroids"].values())
    assert nearest(m, {})[0] == "designer"  # 신호가 하나도 없는 사이트는 디자이너 쪽


def test_detected_builder_means_looks_ai_even_if_nearest_is_designer():
    v = judge(_diag(S02=0.0), {"C07": SignalResult(strength=0.0)}, _tree("https://x.gamma.site/"), PROFILES)
    assert v.nearest == "designer" and v.detected_builder == "gamma" and v.looks_ai
    v = judge(_diag(S02=0.0), {"C07": SignalResult(strength=0.0)}, _tree(), PROFILES)
    assert v.nearest == "designer" and v.detected_builder is None and not v.looks_ai


def test_evidence_names_follow_evidence_order():
    v = judge(_diag(S02=0.0), {"C07": SignalResult(strength=0.9)}, _tree(), PROFILES)
    assert len(v.evidence_names) == len(v.evidence) == 1 and v.evidence_names[0] != "C07"
    assert Verdict.model_validate({"looks_ai": True, "nearest": "x", "distances": {}}).evidence_names == []
