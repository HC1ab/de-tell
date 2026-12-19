"""eval/restyle_eval.py 지표·채택 규칙 (#31). 파이프라인 없이 기록만으로 계산한다."""

import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "restyle_eval", Path(__file__).resolve().parents[1] / "eval" / "restyle_eval.py"
)
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)


def _vec(hue, font="sans", radius=1, shadow=1, temp="cool"):
    return {
        "accent_hue": hue,
        "temperature": temp,
        "font_class": font,
        "radius": radius,
        "shadow": shadow,
        "density": "normal",
    }


def _variant(vec, visible=True, before=40.0, after=8.0, cliche=True, combo="tech_minimal|-|sans", rounds=1):
    return {
        "visible": visible,
        "style_vector": vec,
        "removable_before": before,
        "removable_after": after,
        "regate_rounds": rounds,
        "lock_violations": 0,
        "choice_violations": 0,
        "combo": combo,
        "guards": {"cliche": {"passed": cliche}, "diversity": {"passed": True}},
    }


def _run(site, vecs, orig, **kw):
    return {
        "site": site,
        "condition": "default",
        "plan_valid": True,
        "elapsed_s": 90.0,
        "original_vector": orig,
        "variants": [_variant(v, **kw) for v in vecs],
    }


BASE = [
    _run("a", [_vec(250), _vec(30, "serif", 0, 0, "warm"), _vec(140, "display", 2, 2, "neutral")], _vec(260)),
    _run("b", [_vec(200), _vec(20, "serif", 0, 0, "warm"), _vec(100, "display", 2, 2, "neutral")], _vec(265)),
    {"site": "c", "condition": "default", "error": "NotImplementedError()"},
]


def test_metrics():
    m = ev.compute_metrics(BASE)
    assert m["runs"] == 3 and m["errors"] == 1
    assert m["preservation_pass_rate"] == 1.0
    assert m["removable_removal_rate"] == pytest.approx(0.8)
    assert m["min_pair_distance"] > 1
    assert m["cliche_hit_rate"] == 0.0
    assert m["combo_concentration"] == 1.0
    # 원본은 둘 다 보라색 근처로 비슷했는데 결과는 서로 벌어졌다
    assert m["cross_site_distance_gain"] > 0
    assert m["elapsed_s"] == 90.0 and m["cost_usd"] is None


def test_compare_respects_order():
    base = ev.compute_metrics(BASE)
    # 3순위(제거율)는 좋아졌지만 1순위(보존 통과율)가 나빠짐 → 채택 안 함
    worse_tier1 = [
        _run("a", [_vec(250)], _vec(260), visible=False, after=0.0),
        _run("b", [_vec(200)], _vec(265), after=0.0),
    ]
    ok, why = ev.compare(base, ev.compute_metrics(worse_tier1))
    assert not ok and why.startswith("1순위")

    better = [dict(r) for r in BASE[:2]]
    for r in better:
        r["variants"] = [{**v, "removable_after": 2.0} for v in r["variants"]]
    ok, why = ev.compare(base, ev.compute_metrics(better))
    assert ok and why.startswith("3순위")

    assert ev.compare(base, base) == (False, "달라진 지표 없음")


def test_report_table():
    text = ev.report({"baseline": BASE, "v2": BASE})
    assert "| 1 | 보존 검증 통과율 |" in text
    assert "v2: 채택 안 함" in text


def test_run_passes_renderer_and_unpacks_pipeline_result(tmp_path, monkeypatch):
    """run()이 워커와 같이 renderer를 넘기고, PipelineResult의 variants·plan으로 기록을 만든다 (#102 계약)."""
    import types

    import worker.collector.render as render
    import worker.collector.snapshot as snapshot
    import worker.pipeline as pipeline

    seen = {}

    class FakeRenderer:
        def __enter__(self):
            return "R"

        def __exit__(self, *a):
            return False

    def fake_restyle(snap, sel, *, renderer):
        seen["renderer"] = renderer
        return types.SimpleNamespace(
            variants=["v1", "v2", "v3"],
            plan="P",
            diagnosis="D",
            timed_out=False,
            skipped=[],
            timings={"total": 1.0},
        )

    def fake_record(site, cond, sel, snap, variants, elapsed, plan=None, before=None):
        seen.setdefault("calls", []).append((variants, plan, before))
        return {"site": site, "condition": cond, "variants": []}

    sites = tmp_path / "sites.csv"
    sites.write_text("id,url\nt1,https://example.com/\n", encoding="utf-8")
    monkeypatch.setattr(ev, "SITES", sites)
    monkeypatch.setattr(ev, "RUNS", tmp_path)
    monkeypatch.setattr(ev, "record_from_results", fake_record)
    monkeypatch.setattr(snapshot, "capture_url", lambda url: "SNAP")
    monkeypatch.setattr(render, "Renderer", FakeRenderer)
    monkeypatch.setattr(pipeline, "restyle", fake_restyle)

    rows = ev.load_runs(ev.run(None, "t"))
    assert seen["renderer"] == "R"
    assert seen["calls"][0] == (["v1", "v2", "v3"], "P", "D")
    assert all(
        not r.get("error") and r["timed_out"] is False and r["timings"] == {"total": 1.0} for r in rows
    )
