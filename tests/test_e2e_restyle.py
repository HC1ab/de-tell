"""eval/e2e_restyle.py 기록 요약 (#35 완료 조건 점검). 수집·렌더 없이 요약만 본다."""

import importlib.util
from pathlib import Path

from worker.contracts.diagnosis import Diagnosis, PatternLevel
from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.tokens import CssPatch, TokenPlan, TokenSet, Variant
from worker.pipeline import PipelineResult, VariantResult

_spec = importlib.util.spec_from_file_location(
    "e2e_restyle", Path(__file__).resolve().parents[1] / "eval" / "e2e_restyle.py"
)
e2e = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e2e)


def _result(preserved=(True, True, False), total=92.6) -> PipelineResult:
    variants = [
        VariantResult(
            variant=Variant(label=label, probability=0.3, tokens={}, causes={}),
            patch=CssPatch(css=""),
            tokens=TokenSet(tokens={}),
            guards=[GuardResult(kind=GuardKind.PRESERVATION, passed=p)],
        )
        for label, p in zip(("conservative", "balanced", "bold"), preserved, strict=True)
    ]
    diag = Diagnosis(
        total_score=40, removable_score=30, pattern_count=3, pattern_level=PatternLevel.MEDIUM, signals=[]
    )
    plan = TokenPlan(variants=[v.variant for v in variants], prompt_version="p", model_version="m")
    return PipelineResult(
        variants=variants,
        diagnosis=diag,
        plan=plan,
        plan_rounds=1,
        timed_out=False,
        timings={"total": total},
    )


def test_summarize_passes_within_limit():
    row = e2e.summarize("https://a.example", _result(), collect_s=9.04, total_s=101.66, planner="fake(15s)")
    assert row["ok"] and row["visible"] == 2 and row["restyle_s"] == 92.6
    assert row["collect_s"] == 9.0 and row["end_to_end_s"] == 101.7  # 수집은 앞 단계라 따로 적는다
    assert [v["guards"] for v in row["variants"]][2] == {"preservation": False}


def test_summarize_fails_over_limit_or_nothing_visible():
    assert not e2e.summarize("u", _result(total=181.2), 9, 190.2, "p")["ok"]  # 생성이 3분 넘김
    assert e2e.summarize("u", _result(total=170), 20, 190, "p")["ok"]  # 수집 시간은 3분에 넣지 않는다
    assert not e2e.summarize("u", _result((False, False, False)), 9, 60, "p")["ok"]  # 보여 줄 안이 없음
