"""eval/calibrate_weights.py (#47)."""

import importlib.util
import sys
from pathlib import Path

import pytest

_EVAL = Path(__file__).resolve().parents[1] / "eval"
sys.path.insert(0, str(_EVAL))
_spec = importlib.util.spec_from_file_location("calibrate_weights", _EVAL / "calibrate_weights.py")
cw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cw)

SIG = cw.SIGNALS


def _cfg():
    grades = {"S01": "P0", "S02": "P0", "S03": "P1", "S14": "P2"}
    return {
        "pattern_levels": {"min_strength": 0.1},
        "signals": {
            s: {
                "grade": grades.get(s, "P1"),
                "weight": 9 if grades.get(s) == "P0" else 5,
                "group": "removable",
            }
            for s in SIG
        },
    }


def _row(group, **strengths):
    return {"group": group, **{s: strengths.get(s, 0) for s in SIG}}


def test_propose_stays_in_grade_range_and_follows_gap():
    rows = [_row("ai", S01=1, S02=1, S03=1, S14=1)] * 4 + [_row("designer", S02=1, S03=0.05, S14=1)] * 4
    ai = [r["group"] == "ai" for r in rows]
    w = cw.propose(rows, ai, _cfg())
    assert w["S01"] == 10  # 차이 100%p → P0 최댓값
    assert w["S02"] == 8  # 차이 0 → P0 최솟값
    assert w["S03"] == 6  # 디자이너 0.05는 min_strength 이하라 출현 아님 → 차이 100%p
    assert w["S14"] == 3  # P2는 3 고정
    assert w["S05"] == 5  # 양쪽 0% → 지금 배점 유지


def test_total_matches_diagnose_formula():
    w = {s: 1 for s in SIG}
    assert cw.total(_row("ai", S01=1), w) == pytest.approx(100 / len(SIG))


def test_nested_cv_separable():
    rows = [_row("ai", S01=1, S03=0.8) for _ in range(10)] + [_row("designer", S03=0.2) for _ in range(10)]
    ai = [r["group"] == "ai" for r in rows]
    f, per_fold = cw.nested_cv(rows, ai, _cfg())
    assert f == 1 and len(per_fold) == 5


def test_report_runs():
    rows = [_row("ai", S01=1) for _ in range(5)] + [_row("designer") for _ in range(5)]
    out = cw.report(rows, _cfg())
    assert "5겹 F1" in out and "| S01 | P0 | 100% | 0% | 9 | 10 ← | ✓ |" in out


def test_promoted_candidate_counts_in_score():
    rows = [{**_row("ai"), "C04": 1} for _ in range(10)] + [{**_row("designer"), "C04": 0} for _ in range(10)]
    cfg = cw.with_promoted(_cfg(), ["C04=P2"])
    assert cfg["signals"]["C04"]["weight"] == 3
    assert "C04" not in _cfg()["signals"]  # 원본 설정은 그대로
    table = cw.promotion_table(rows, _cfg(), [[], ["C04=P2"]])
    # 후보 없이는 점수가 모두 0이라 전부 AI로 판정 → F1 0.67, 후보를 넣으면 완벽히 갈림
    assert "| 없음 (지금) | 0.67 |" in table and "| C04=P2 | 1.00 |" in table
