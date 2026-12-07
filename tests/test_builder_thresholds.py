"""eval/builder_thresholds.py (빌더별·통합 기준점)."""

import importlib.util
import sys
from pathlib import Path

_EVAL = Path(__file__).resolve().parents[1] / "eval"
sys.path.insert(0, str(_EVAL))
_spec = importlib.util.spec_from_file_location("builder_thresholds", _EVAL / "builder_thresholds.py")
bt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bt)

FEATS = ["S02", "S15", "C07"]
W = {"S02": 10.0, "S15": 3.0, "C07": 5.0}


def _r(**s):
    return {k: s.get(k, 0) for k in FEATS}


def test_select_keeps_only_signals_with_gap():
    ai = [_r(S02=1, C07=1)] * 4 + [_r(C07=1)] * 1
    de = [_r(S15=1)] * 5
    assert bt.select(ai, de, FEATS) == ["S02", "C07"]  # S15는 디자이너 쪽이 더 많음


def test_score_uses_profile_only():
    assert bt.score(_r(S02=1, S15=1), ["S02"], W) == 100
    assert bt.score(_r(S02=1), [], W) == 0


def test_cv_separates_builder_from_designer():
    ai = [_r(C07=1, S15=0.5) for _ in range(10)]
    de = [_r(S15=0.2) for _ in range(10)]
    res = bt.cv(ai + de, [1] * 10 + [0] * 10, W, FEATS)
    assert res["f1"] == 1 and res["fpr"] == 0
    assert all(p == ["C07"] for p in res["profiles"])  # S15는 양쪽 다 출현해 빠지고, 폴드마다 같은 프로필


def test_builder_of():
    assert bt.builder_of({"group": "designer", "builder": "custom"}) == "designer"
    assert bt.builder_of({"group": "ai", "builder": "replit(추정)"}) == "replit"
    assert bt.builder_of({"group": "ai", "builder": "vibe-coding(추정)"}) == "other"


def test_routed_uses_builder_profile():
    """빌더 전용 신호(C07)만 있는 빌더도, 빌더 인식이면 잡는다."""
    by = {
        "gamma": [_r(C07=1) for _ in range(6)],
        "lovable": [_r(S02=1) for _ in range(6)],
        "designer": [_r() for _ in range(10)],
    }
    res = bt.routed_cv(by, W, FEATS, unified_profile=["S02", "C07"])
    assert res["f1"] == 1 and res["fpr"] == 0


def test_nearest_profile_assigns_closest_builder():
    by = {
        "gamma": [_r(C07=1) for _ in range(6)],
        "lovable": [_r(S02=1) for _ in range(6)],
        "designer": [_r(S15=0.3) for _ in range(10)],
    }
    res = bt.nearest_cv(by, FEATS)
    assert res["f1"] == 1 and res["fpr"] == 0
    assert res["per"]["gamma"]["same_builder"] == 1 and res["per"]["lovable"]["same_builder"] == 1


def test_nearest_feats_drops_signals_without_gap():
    """디자이너와 출현율 차이가 없는 신호(S15)는 거리에서 뺀다."""
    rows = (
        [(_r(C07=1, S15=1), "gamma")] * 5
        + [(_r(S02=1, S15=1), "lovable")] * 5
        + [(_r(S15=1), "designer")] * 5
    )
    assert bt.nearest_feats(rows, ["gamma", "lovable", "designer"], FEATS) == ["S02", "C07"]


def test_nearest_feats_falls_back_when_nothing_selected():
    """고른 특징이 없으면 거리가 전부 0이 되므로 전체 특징을 쓴다 (#128 리뷰)."""
    rows = [(_r(S15=1), "gamma")] * 3 + [(_r(S15=1), "designer")] * 3
    assert bt.nearest_feats(rows, ["gamma", "designer"], FEATS) == FEATS
