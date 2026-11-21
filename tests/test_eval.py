"""eval/signal_eval.py 지표 함수 (#23)."""

import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "signal_eval", Path(__file__).resolve().parents[1] / "eval" / "signal_eval.py"
)
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)


def test_precision_recall():
    p, r, c = ev.precision_recall([1, 1, 0, 0], [1, 0, 1, 0])
    assert (p, r, c) == (0.5, 0.5, {"tp": 1, "fp": 1, "fn": 1})
    assert ev.precision_recall([0, 0], [0, 0])[:2] == (None, None)  # 예측도 정답도 없으면 정의 안 됨


def test_f1():
    assert ev.f1([1, 1, 0], [1, 1, 0]) == 1
    assert ev.f1([1, 0], [0, 1]) == 0


def test_cohen_kappa():
    assert ev.cohen_kappa([1, 0, 1, 0], [1, 0, 1, 0]) == 1
    assert ev.cohen_kappa([1, 1, 0, 0], [1, 0, 1, 0]) == pytest.approx(0.0)
    assert ev.cohen_kappa([1, 1], [1, 1]) == 1  # 모두 같은 값


def test_cv_f1_separable_scores():
    scores = [80, 70, 60, 55, 65, 75, 72, 58, 62, 68] + [5, 10, 20, 15, 8, 12, 18, 3, 25, 9]
    truth = [1] * 10 + [0] * 10
    f, ths = ev.cv_f1(scores, truth)
    assert f == 1 and len(ths) == 5 and all(25 < t <= 55 for t in ths)


def test_cv_f1_noise_is_low():
    scores = list(range(20))
    truth = [i % 2 for i in range(20)]
    assert ev.cv_f1(scores, truth)[0] < 0.8


def _csv(path, header, rows):
    path.write_text(
        "\n".join([",".join(header), *(",".join(map(str, r)) for r in rows)]) + "\n", encoding="utf-8"
    )


def test_score_report(tmp_path, monkeypatch):
    sig = ev.SIGNALS
    pred = tmp_path / "pred.csv"
    head = ["site_id", "group", "total", "removable", "level", "korean_default_font", "error", *sig]
    _csv(pred, head, [
        ["ai01", "ai", 60, 40, "high", 1, "", 1, *[0] * 16],
        ["ai02", "ai", 50, 30, "high", 1, "", 1, *[0] * 16],
        ["de01", "designer", 5, 0, "low", 0, "", 1, *[0] * 16],  # S01 오탐
        ["de02", "designer", 0, 0, "low", 1, "", *[0] * 17],
        ["de03", "designer", 0, 0, "low", 0, "NAVIGATION_FAILED", *[0] * 17],  # 수집 실패는 뺀다
    ])  # fmt: skip
    labels = tmp_path / "labels"
    labels.mkdir()
    _csv(labels / "assignment.csv", ["site_id", "url", "labeler", "second_labeler"],
         [["ai01", "u", "kim", "lee"], ["ai02", "u", "kim", ""], ["de01", "u", "kim", ""]])  # fmt: skip
    lhead = ["site_id", "labeler", *sig, "looks_ai", "korean_default_font", "evidence", "note"]
    _csv(labels / "kim.csv", lhead, [
        ["ai01", "kim", 1, *[0] * 16, 1, 1, "", ""],
        ["ai02", "kim", 1, *[0] * 16, 1, 1, "", ""],
        ["de01", "kim", 0, *[0] * 16, 0, 0, "", ""],
    ])  # fmt: skip
    _csv(labels / "lee.csv", lhead, [["ai01", "lee", 1, *[0] * 16, 1, 0, "", ""]])
    _csv(labels / "_template.csv", lhead, [["ai01", "x", *[1] * 17, 1, 1, "", ""]])  # 집계에서 빠져야 함
    monkeypatch.setattr(ev, "PRED", pred)
    monkeypatch.setattr(ev, "LABELS", labels)

    report = ev.score(0.0)
    assert "예측 4개, 그중 라벨 있는 사이트 3개" in report
    assert "| S01 | 0.67 | 1.00 | 2 | 1 | 0 | 2 |" in report
    assert "S01 정밀도 0.67: 오탐 de01" in report
    assert "AI 100% − 디자이너 0% = **100%p** → S05 목록에" in report  # 라벨 기준
    assert "| S01 | 100% | 50% | +50%p |" in report  # 출현율은 예측 기준
    assert "교차 라벨 일치도" in report


def test_score_reports_candidates(tmp_path, monkeypatch):
    pred = tmp_path / "pred.csv"
    head = [
        "site_id",
        "group",
        "total",
        "removable",
        "level",
        "korean_default_font",
        "error",
        *ev.SIGNALS,
        *ev.CANDS,
    ]
    _csv(pred, head, [
        ["ai01", "ai", 10, 5, "low", 0, "", *[0] * 17, 1, *[0] * 5],
        ["de01", "designer", 0, 0, "low", 0, "", *[0] * 17, 0, *[0] * 5],
    ])  # fmt: skip
    labels = tmp_path / "labels"
    labels.mkdir()
    _csv(labels / "assignment.csv", ["site_id", "url", "labeler", "second_labeler"], [])
    monkeypatch.setattr(ev, "PRED", pred)
    monkeypatch.setattr(ev, "LABELS", labels)
    report = ev.score(0.0)
    assert "후보 신호 출현율" in report and "| C01 | 100% | 0% | +100%p | 1.00 | 0.00 |" in report
