"""안별 신호 점수 전후 (#114)."""

from worker.contracts.diagnosis import Diagnosis, FixGroup, Grade, PatternLevel, SignalScore, signal_deltas


def _sig(sid, strength, weight=10):
    return SignalScore(
        id=sid, name=f"신호 {sid}", area="color", grade=Grade.P0, weight=weight,
        group=FixGroup.REMOVABLE, strength=strength, score=weight * strength,
    )  # fmt: skip


def _diag(*sigs):
    return Diagnosis(
        total_score=sum(s.score for s in sigs), removable_score=0, pattern_count=0,
        pattern_level=PatternLevel.LOW, signals=list(sigs),
    )  # fmt: skip


def test_pairs_before_and_after_by_signal():
    before = _diag(_sig("S01", 1.0), _sig("S02", 0.5), _sig("S05", 0.0))
    after = _diag(_sig("S01", 0.0), _sig("S02", 0.5), _sig("S05", 0.0))
    d = {x.id: x for x in signal_deltas(before, after)}
    assert set(d) == {"S01", "S02"}  # 전후 모두 0인 S05는 뺀다
    assert (d["S01"].score_before, d["S01"].score_after) == (10, 0)
    assert (d["S02"].strength_before, d["S02"].strength_after) == (0.5, 0.5)
    assert d["S01"].name == "신호 S01" and d["S01"].grade == Grade.P0


def test_missing_after_means_unknown_as_zero():
    """수정 후 진단이 없으면(재진단 전에 시간 제한) 수정 후 값은 0으로 둔다."""
    d = signal_deltas(_diag(_sig("S01", 1.0)), None)
    assert d[0].score_after == 0 and d[0].strength_after == 0
