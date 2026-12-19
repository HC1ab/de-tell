"""3안 생성 파이프라인 흐름 (#35). 단계 함수는 가짜로 바꿔 끼우고 순서·재시도·시간 제한만 본다."""

from __future__ import annotations

import pytest

from worker import pipeline
from worker.collector.schema import DESKTOP, MOBILE, BBox, PageInfo, StyleNode, StyleTree
from worker.collector.snapshot import Snapshot, ViewportCapture
from worker.contracts.diagnosis import Diagnosis, PatternLevel
from worker.contracts.dna import DnaSource, PaletteColor, StyleDna
from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.selection import Locks, RefAttr, Selection
from worker.contracts.style import Density, FontClass, RadiusGrade, ShadowGrade, StyleVector, Temperature
from worker.contracts.tokens import (
    Cause,
    CauseType,
    Change,
    CssPatch,
    Token,
    TokenPlan,
    TokenRole,
    TokenSet,
    Variant,
)
from worker.reference.blend import BlendVariant


def _tree(vp) -> StyleTree:
    page = PageInfo(
        url="u", final_url="u", title="", lang="ko", viewport=vp, doc_width=vp.width, doc_height=900,
        root_vars={}, fonts=[], stylesheets=[],
    )  # fmt: skip
    return StyleTree(
        page=page,
        nodes=[
            StyleNode(
                id=0,
                parent=None,
                depth=0,
                tag="html",
                selector="html",
                bbox=BBox(x=0, y=0, w=1, h=1),
                visible=True,
            )
        ],
    )


SNAP = Snapshot(
    url="u", final_url="u", status=200, elapsed_s=0,
    captures={
        "desktop": ViewportCapture(viewport=DESKTOP, html="<html></html>", tree=_tree(DESKTOP), screenshot=b""),
        "mobile": ViewportCapture(viewport=MOBILE, html="<html></html>", tree=_tree(MOBILE), screenshot=b""),
    },
)  # fmt: skip
ORIGINAL = TokenSet(tokens={TokenRole.PRIMARY: Token(role=TokenRole.PRIMARY, type="color", value="#6366f1")})
LABELS = ("conservative", "balanced", "bold")


def _plan(colors=("#1f6f5c", "#b4532a", "#2b4c7e")) -> TokenPlan:
    return TokenPlan(
        variants=[
            Variant(
                label=label,
                probability=0.3,
                tokens={TokenRole.PRIMARY: c},
                causes={TokenRole.PRIMARY: [Cause(type=CauseType.SIGNAL, id="S01")]},
            )  # fmt: skip
            for label, c in zip(LABELS, colors, strict=True)
        ],
        prompt_version="token_plan.v1",
        model_version="fake",
    )


def _vec(hue: float) -> StyleVector:
    return StyleVector(
        accent_hue=hue, temperature=Temperature.NEUTRAL, font_class=FontClass.SANS,
        radius=RadiusGrade.SOFT, shadow=ShadowGrade.NONE, density=Density.NORMAL,
    )  # fmt: skip


class FakeRenderer:
    def __init__(self):
        self.calls: list[str] = []

    def render(self, snapshot, patch=None):
        self.calls.append(patch.css if patch else "")
        return {
            n: ViewportCapture(viewport=c.viewport, html=c.html, tree=c.tree, screenshot=b"png")
            for n, c in snapshot.captures.items()
        }


@pytest.fixture
def stages(monkeypatch):
    """모든 단계가 통과하는 기본 가짜. 테스트마다 일부를 바꿔 끼운다."""
    calls: dict[str, list] = {"plan": [], "rules": [], "regate": 0}
    diag = Diagnosis(
        total_score=40, removable_score=30, pattern_count=3, pattern_level=PatternLevel.MEDIUM, signals=[]
    )

    def plan_tokens(diagnosis, selection, original, dna=None, retry_axes=None, **kw):
        calls["plan"].append(retry_axes)
        return _plan()

    def build_patch(tree, original, variant, locks):
        c = variant.tokens[TokenRole.PRIMARY]
        return CssPatch(
            css=f":root{{--primary:{c}}}",
            changes=[
                Change(
                    cause=Cause(type=CauseType.SIGNAL, id="S01"),
                    selector=":root",
                    property="--primary",
                    before="#6366f1",
                    after=c,
                )
            ],
        )

    def apply_rules(tree, diagnosis, patch, selection, only=None):
        calls["rules"].append(only)
        return patch

    def regate(patched, selection):
        calls["regate"] += 1
        return GuardResult(kind=GuardKind.REGATE, passed=True)

    hues = iter([160, 30, 220] * 10)
    monkeypatch.setattr(pipeline, "diagnose", lambda *a, **k: diag)
    monkeypatch.setattr(pipeline, "bind_tokens", lambda tree, locks: ORIGINAL)
    monkeypatch.setattr(pipeline, "plan_tokens", plan_tokens)
    monkeypatch.setattr(pipeline, "build_patch", build_patch)
    monkeypatch.setattr(pipeline, "apply_rules", apply_rules)
    monkeypatch.setattr(
        pipeline,
        "check_preservation",
        lambda base, patched: GuardResult(kind=GuardKind.PRESERVATION, passed=True),
    )
    monkeypatch.setattr(pipeline, "regate", regate)
    monkeypatch.setattr(pipeline, "style_vector", lambda tokens: _vec(next(hues)))
    monkeypatch.setattr(
        pipeline,
        "check_diversity",
        lambda vectors, color_fixed, **kw: GuardResult(kind=GuardKind.DIVERSITY, passed=True),
    )
    monkeypatch.setattr(
        pipeline, "check_cliche", lambda tokens, selection: GuardResult(kind=GuardKind.CLICHE, passed=True)
    )
    return calls


def test_three_variants_with_all_guards(stages):
    r = pipeline.restyle(SNAP, Selection(), renderer=(rend := FakeRenderer()))
    assert [v.variant.label for v in r.variants] == list(LABELS)
    assert all(v.visible for v in r.variants)
    for v in r.variants:
        assert {g.kind for g in v.guards} == {
            GuardKind.PRESERVATION,
            GuardKind.REGATE,
            GuardKind.DIVERSITY,
            GuardKind.CLICHE,
        }
        assert v.captures["desktop"].screenshot == b"png" and v.vector is not None
        assert v.tokens.tokens[TokenRole.PRIMARY].value == v.variant.tokens[TokenRole.PRIMARY]
    assert rend.calls[0] == ""  # 기준선(빈 패치)을 먼저 렌더
    assert r.plan_rounds == 1 and not r.timed_out
    assert {"diagnose", "plan", "patch", "render", "guards", "total"} <= set(r.timings)


def test_locked_token_is_not_changed(stages, monkeypatch):
    locked = TokenSet(
        tokens={TokenRole.PRIMARY: Token(role=TokenRole.PRIMARY, type="color", value="#6366f1", locked=True)}
    )
    monkeypatch.setattr(pipeline, "bind_tokens", lambda tree, locks: locked)
    r = pipeline.restyle(SNAP, Selection(locks=Locks(colors=["#6366f1"])), renderer=FakeRenderer())
    assert {v.tokens.tokens[TokenRole.PRIMARY].value for v in r.variants} == {"#6366f1"}  # FR-06


def test_regate_reapplies_only_remaining_signals(stages, monkeypatch):
    results = iter([False, False, True] + [True] * 10)

    def regate(patched, selection):
        ok = next(results)
        return GuardResult(kind=GuardKind.REGATE, passed=ok, retry_signals=[] if ok else ["S01", "S05"])

    monkeypatch.setattr(pipeline, "regate", regate)
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert r.variants[0].fix_rounds == 3
    assert stages["rules"][:3] == [None, {"S01", "S05"}, {"S01", "S05"}]  # 첫 적용 뒤 남은 신호만 다시
    assert r.remaining_signals == []


def test_regate_gives_up_after_three_rounds(stages, monkeypatch):
    monkeypatch.setattr(
        pipeline,
        "regate",
        lambda p, s: GuardResult(
            kind=GuardKind.REGATE, passed=False, retry_signals=["S09"], reasons=["가운데 정렬 남음"]
        ),
    )
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert all(v.fix_rounds == pipeline.MAX_FIX_ROUNDS for v in r.variants)
    assert r.remaining_signals == ["S09"]  # 화면에 남은 신호와 이유를 보여 준다


def test_diversity_failure_redraws_failed_axes(stages, monkeypatch):
    verdicts = iter([False, True])
    monkeypatch.setattr(
        pipeline,
        "check_diversity",
        lambda vectors, color_fixed, **kw: (
            ok := next(verdicts),
            GuardResult(kind=GuardKind.DIVERSITY, passed=ok, retry_axes=[] if ok else ["font_class"]),
        )[1],
    )
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert stages["plan"] == [None, ["font_class"]]
    assert r.plan_rounds == 2
    assert all(v.guard(GuardKind.DIVERSITY).passed for v in r.variants)


def test_preservation_failure_hides_variant(stages, monkeypatch):
    verdicts = iter([True, False, True])
    monkeypatch.setattr(
        pipeline,
        "check_preservation",
        lambda b, p: GuardResult(kind=GuardKind.PRESERVATION, passed=next(verdicts)),
    )
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert [v.visible for v in r.variants] == [True, False, True]


def test_time_limit_returns_partial_result(stages):
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer(), time_limit_s=0)
    assert r.timed_out
    assert len(r.variants) == 1  # 그때까지 만든 결과를 돌려준다


def test_progress_reported(stages):
    steps: list[tuple[str, int]] = []
    pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer(), progress=lambda s, p: steps.append((s, p)))
    pcts = [p for _, p in steps]
    assert pcts == sorted(pcts) and pcts[0] < 10 and pcts[-1] >= 95


def test_progress_never_goes_backwards_on_redraw(stages, monkeypatch):
    verdicts = iter([False, False, True])
    monkeypatch.setattr(
        pipeline,
        "check_diversity",
        lambda vectors, color_fixed, **kw: (
            ok := next(verdicts),
            GuardResult(kind=GuardKind.DIVERSITY, passed=ok, retry_axes=[] if ok else ["radius"]),
        )[1],
    )
    pcts: list[int] = []
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer(), progress=lambda s, p: pcts.append(p))
    assert r.plan_rounds == 3
    assert pcts == sorted(pcts), pcts


def test_diversity_gets_accent_colors_and_fixed_axes(stages, monkeypatch):
    from worker.contracts.selection import RefAttr

    seen = {}

    def check(vectors, color_fixed, **kw):
        seen.update(kw, color_fixed=color_fixed)
        return GuardResult(kind=GuardKind.DIVERSITY, passed=True)

    monkeypatch.setattr(pipeline, "check_diversity", check)
    pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert seen["accent_colors"] == ["#1f6f5c", "#b4532a", "#2b4c7e"]  # 안별 주색 (강조 토큰이 없을 때)
    assert seen["fixed_axes"] == [] and seen["color_fixed"] is False

    sel = Selection(
        locks=Locks(colors=["#6366f1"]), reference_attrs=[RefAttr.FONT, RefAttr.SHAPE], reference_strength=60
    )
    pipeline.restyle(SNAP, sel, renderer=FakeRenderer())
    assert seen["color_fixed"] is True
    assert seen["fixed_axes"] == ["accent_hue", "temperature", "font_class", "radius", "shadow"]


def test_real_diversity_guard_redraws_similar_accents(stages, monkeypatch):
    """HC1ab의 실제 style_vector·check_diversity(#42)와 연결: 강조색이 거의 같으면 걸린 안만 다시 뽑는다 (#92-2)."""
    from worker.guards import diversity

    monkeypatch.setattr(pipeline, "style_vector", diversity.style_vector)
    monkeypatch.setattr(pipeline, "check_diversity", diversity.check_diversity)
    first_plan = _plan(("#1f6f5c", "#1f6f5d", "#1f6f5e"))
    redraw = _plan(("#000000", "#c2410c", "#1d4ed8"))  # 다시 뽑을 때 planner가 3안을 모두 내도 고른 안만 쓴다
    calls = []

    def plan_tokens(diagnosis, selection, original, dna=None, retry_axes=None, **kw):
        calls.append((retry_axes, kw["retry_variants"]))
        return first_plan if kw["previous"] is None else redraw

    monkeypatch.setattr(pipeline, "plan_tokens", plan_tokens)
    rend = FakeRenderer()
    r = pipeline.restyle(SNAP, Selection(), renderer=rend)
    # 1회차: 초록 3개 → 실패 쌍에 가장 많이 나온 뒤쪽 안(3안)만, 2회차: 남은 1·2안 쌍 → 2안만
    assert [c[1] for c in calls] == [None, [2], [1]] and calls[1][0]
    assert [v.variant.tokens[TokenRole.PRIMARY] for v in r.variants] == ["#1f6f5c", "#c2410c", "#1d4ed8"]
    assert [v.plan_round for v in r.variants] == [1, 3, 2]
    assert len(rend.calls) == 1 + 3 + 1 + 1  # 기준선 + 1회차 3안 + 다시 뽑은 안만 렌더
    first = r.variants[0].guard(GuardKind.DIVERSITY)
    assert r.plan_rounds == 3 and first.passed and first.details["rule"] == "basic"
    assert all(p["accent_delta_e"] is not None for p in first.details["pairs"])  # 색차 검사가 실제로 돌았다


def test_diagnosis_after_comes_from_last_regate_round(stages, monkeypatch):
    """수정 후 점수(#92-5): 마지막 보정 회차의 게이트 진단을 쓰고, 저장되는 게이트 결과에서는 뺀다."""
    from worker.guards.regate import DIAGNOSIS_KEY

    scores = iter([30.0, 12.0] + [8.0] * 10)

    def regate(patched, selection):
        s = next(scores)
        after = Diagnosis(
            total_score=s, removable_score=0, pattern_count=1, pattern_level=PatternLevel.LOW, signals=[]
        )
        ok = s < 20
        return GuardResult(
            kind=GuardKind.REGATE,
            passed=ok,
            retry_signals=[] if ok else ["S01"],
            details={"total_score": s, DIAGNOSIS_KEY: after.model_dump(mode="json")},
        )

    monkeypatch.setattr(pipeline, "regate", regate)
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    first = r.variants[0]
    assert first.fix_rounds == 2 and first.diagnosis_after.total_score == 12.0
    assert DIAGNOSIS_KEY not in first.guard(GuardKind.REGATE).details  # guard_checks는 가볍게
    assert first.guard(GuardKind.REGATE).details["total_score"] == 12.0


def test_diagnosis_after_empty_when_gate_gives_none(stages):
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert all(v.diagnosis_after is None for v in r.variants)


# ───────────── #92: 재생성·숨김·참고 가드·시간 예산 ─────────────

DNA = StyleDna(source=DnaSource.URL, palette=[PaletteColor(hex="#0f766e", role="primary", area=0.2)])
REF_SEL = Selection(reference_attrs=[RefAttr.COLOR], reference_strength=90)


def _fake_blend(seen: list):
    """강도를 기록하고, 강도에 따라 다른 주색을 고정한다."""

    def blend_variants(original, dna, selection):
        seen.append(selection.reference_strength)
        s = selection.reference_strength
        return [
            BlendVariant(
                attrs=list(selection.reference_attrs),
                tokens={TokenRole.PRIMARY: f"#0f76{s:02d}"},
                applied={TokenRole.PRIMARY: s / 100},
                retention=round(1 - s / 100, 3),
                reflection=s / 100,
            )
            for _ in range(3)
        ]

    return blend_variants


def _ref_guard(verdicts: dict[int, list[dict]], seen: list):
    """강도별 판정. verdicts[strength] = details 목록 (호출 순서대로 꺼냄, 비면 통과)."""

    def check_reference(vector, dna, patched, reference_tree=None, **kw):
        seen.append({"reference_tree": reference_tree} | kw)
        queue = verdicts.get(kw["strength"], [])
        details = queue.pop(0) if queue else {}
        return GuardResult(
            kind=GuardKind.REFERENCE, passed=not details, details={"different_axes_count": 3} | details
        )

    return check_reference


def test_diversity_redraws_only_the_variant_the_guard_picks(stages, monkeypatch):
    verdicts = iter([False, True])
    monkeypatch.setattr(
        pipeline,
        "check_diversity",
        lambda vectors, color_fixed, **kw: (
            ok := next(verdicts),
            GuardResult(
                kind=GuardKind.DIVERSITY,
                passed=ok,
                retry_axes=[] if ok else ["radius"],
                details={} if ok else {"retry_variant": 2},
            ),
        )[1],
    )
    seen = []

    def plan_tokens(diagnosis, selection, original, dna=None, retry_axes=None, **kw):
        seen.append((retry_axes, kw["retry_variants"], kw["previous"] is not None))
        return _plan(
            ("#111111", "#222222", "#333333") if kw["previous"] else ("#1f6f5c", "#b4532a", "#2b4c7e")
        )

    monkeypatch.setattr(pipeline, "plan_tokens", plan_tokens)
    rend = FakeRenderer()
    r = pipeline.restyle(SNAP, Selection(), renderer=rend)
    assert seen == [(None, None, False), (["radius"], [2], True)]
    # 1·2안은 직전 것 그대로 (planner가 다른 값을 내도), 3안만 새로
    assert [v.variant.tokens[TokenRole.PRIMARY] for v in r.variants] == ["#1f6f5c", "#b4532a", "#333333"]
    assert r.plan.variants[0].tokens[TokenRole.PRIMARY] == "#1f6f5c"
    assert len(rend.calls) == 1 + 3 + 1  # 다시 뽑지 않은 안은 다시 렌더하지 않는다
    assert all(len([g for g in v.guards if g.kind == GuardKind.DIVERSITY]) == 1 for v in r.variants)
    assert all(v.guard(GuardKind.DIVERSITY).passed for v in r.variants)


def test_cliche_failure_redraws_only_that_variant(stages, monkeypatch):
    calls = iter([True, False, True] + [True] * 10)
    monkeypatch.setattr(
        pipeline,
        "check_cliche",
        lambda tokens, selection: (
            ok := next(calls),
            GuardResult(kind=GuardKind.CLICHE, passed=ok, retry_axes=[] if ok else ["font_class"]),
        )[1],
    )
    seen = []
    monkeypatch.setattr(
        pipeline,
        "plan_tokens",
        lambda *a, retry_axes=None, **kw: (seen.append((retry_axes, kw["retry_variants"])), _plan())[1],
    )
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert seen == [(None, None), (["font_class"], [1])]
    assert [v.plan_round for v in r.variants] == [1, 2, 1]


def test_fixed_reference_tokens_override_planner(stages, monkeypatch):
    blended = []
    monkeypatch.setattr(pipeline, "blend_variants", _fake_blend(blended))
    monkeypatch.setattr(pipeline, "check_reference", _ref_guard({}, []))
    got = {}
    monkeypatch.setattr(
        pipeline, "plan_tokens", lambda *a, **kw: (got.update(kw), _plan())[1]
    )  # planner가 고정 값을 무시해도
    r = pipeline.restyle(SNAP, REF_SEL, renderer=FakeRenderer(), dna=DNA)
    assert got["fixed"] == [{TokenRole.PRIMARY: "#0f7690"}] * 3
    for v in r.variants:
        assert v.variant.tokens[TokenRole.PRIMARY] == "#0f7690"
        assert v.variant.causes[TokenRole.PRIMARY] == [
            Cause(type=CauseType.USER_CHOICE, id="reference.color")
        ]


def test_reference_guard_lowers_strength_then_passes(stages, monkeypatch):
    blended, checked = [], []
    monkeypatch.setattr(pipeline, "blend_variants", _fake_blend(blended))
    # 90%: 2안만 실패 → 60%로 낮춰 2안만 다시. 60%는 통과
    verdicts = {90: [{}, {"lower_strength_to": 60}, {}, {}, {}, {}]}
    monkeypatch.setattr(pipeline, "check_reference", _ref_guard(verdicts, checked))
    seen = []
    monkeypatch.setattr(
        pipeline, "plan_tokens", lambda *a, **kw: (seen.append(kw["retry_variants"]), _plan())[1]
    )
    ref_snap = Snapshot(
        url="r", final_url="r", status=200, elapsed_s=0, captures={"desktop": SNAP.captures["desktop"]}
    )
    r = pipeline.restyle(SNAP, REF_SEL, renderer=FakeRenderer(), dna=DNA, reference_snapshot=ref_snap)

    assert seen == [None, [1]] and r.plan_rounds == 2
    assert 60 in blended  # 낮춘 강도로 blend를 다시 했다
    assert [v.reference.strength for v in r.variants] == [90, 60, 90]
    assert r.variants[1].variant.tokens[TokenRole.PRIMARY] == "#0f7660"
    assert all(v.visible for v in r.variants)
    m = r.variants[1].guard(GuardKind.REFERENCE).details["metrics"]
    assert m == {"strength": 60, "stack": 1, "retention": 0.4, "reflection": 0.6, "different_axes": 3}
    # 가드에 넘기는 값 (#92-3)
    first = checked[0]
    assert first["reference_tree"] is ref_snap.captures["desktop"].tree
    assert set(first["original"]) == {"desktop", "mobile"} and first["strength"] == 90
    assert first["preservation"].kind == GuardKind.PRESERVATION


def test_reference_guard_hides_variant_at_lowest_strength(stages, monkeypatch):
    monkeypatch.setattr(pipeline, "blend_variants", _fake_blend([]))
    sel = Selection(reference_attrs=[RefAttr.COLOR], reference_strength=30)
    verdicts = {30: [{"hide": True, "lower_strength_to": None}] + [{}] * 10}
    monkeypatch.setattr(pipeline, "check_reference", _ref_guard(verdicts, []))
    r = pipeline.restyle(SNAP, sel, renderer=FakeRenderer(), dna=DNA)
    assert r.plan_rounds == 1  # 낮출 강도가 없으면 다시 뽑지 않고 숨긴다
    assert [v.visible for v in r.variants] == [False, True, True]


def test_reference_guard_still_failing_after_last_round_hides(stages, monkeypatch):
    monkeypatch.setattr(pipeline, "blend_variants", _fake_blend([]))
    monkeypatch.setattr(pipeline, "MAX_PLAN_ROUNDS", 2)
    verdicts = {90: [{"lower_strength_to": 60}], 60: [{"lower_strength_to": 30}]}  # 1안: 90 실패 → 60도 실패
    monkeypatch.setattr(pipeline, "check_reference", _ref_guard(verdicts, []))
    r = pipeline.restyle(SNAP, REF_SEL, renderer=FakeRenderer(), dna=DNA)
    assert r.plan_rounds == 2
    assert [v.visible for v in r.variants] == [False, True, True]  # 회차가 떨어져도 미달이면 숨긴다


def test_stack_counts_only_when_all_three_attrs(stages, monkeypatch):
    seen = {}

    def check(vectors, color_fixed, **kw):
        seen.update(kw)
        return GuardResult(kind=GuardKind.DIVERSITY, passed=True)

    def blend_variants(original, dna, selection):
        attrs = [
            [RefAttr.COLOR],
            [RefAttr.COLOR, RefAttr.SHAPE],
            [RefAttr.COLOR, RefAttr.SHAPE, RefAttr.FONT],
        ]
        return [BlendVariant(attrs=a) for a in attrs]

    monkeypatch.setattr(pipeline, "check_diversity", check)
    monkeypatch.setattr(pipeline, "blend_variants", blend_variants)
    monkeypatch.setattr(pipeline, "check_reference", _ref_guard({}, []))
    sel = Selection(reference_attrs=[RefAttr.COLOR, RefAttr.SHAPE, RefAttr.FONT], reference_strength=60)
    pipeline.restyle(SNAP, sel, renderer=FakeRenderer(), dna=DNA)
    assert seen["stack_counts"] == [1, 2, 3]
    pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert seen["stack_counts"] is None


def test_budget_skips_fix_rounds_before_variants(stages, monkeypatch):
    """시간이 모자라면 보정 추가 회차부터 줄인다. 1회차 3안은 모두 만든다 (#92-4)."""
    monkeypatch.setattr(
        pipeline,
        "regate",
        lambda p, s: GuardResult(kind=GuardKind.REGATE, passed=False, retry_signals=["S01"]),
    )
    monkeypatch.setattr(pipeline, "ESTIMATE_S", {"plan": 1, "render": 1, "variant": 1000})
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer(), time_limit_s=100)
    assert len(r.variants) == 3 and not r.timed_out
    # 첫 안의 1회차가 재어지면 추정이 실제 값으로 바뀌어 뒤 안들은 보정을 다 돈다
    assert r.variants[0].fix_rounds == 1 and r.variants[2].fix_rounds == pipeline.MAX_FIX_ROUNDS
    assert "fix_round" in r.skipped


def test_diversity_failure_without_free_axes_does_not_redraw(stages, monkeypatch):
    """다시 뽑을 축이 없으면(전부 사용자가 정한 축) 다시 뽑지 않는다. 실패는 기록에 남는다 (#117)."""
    monkeypatch.setattr(
        pipeline,
        "check_diversity",
        lambda vectors, color_fixed, **kw: GuardResult(
            kind=GuardKind.DIVERSITY, passed=False, reasons=["벌릴 수 없음"], retry_axes=[]
        ),
    )
    seen = []
    monkeypatch.setattr(
        pipeline, "plan_tokens", lambda *a, **kw: (seen.append(kw["retry_variants"]), _plan())[1]
    )
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert seen == [None] and r.plan_rounds == 1
    assert all(not v.guard(GuardKind.DIVERSITY).passed for v in r.variants)


def test_budget_skips_plan_round_when_short(stages, monkeypatch):
    monkeypatch.setattr(
        pipeline,
        "check_diversity",
        lambda vectors, color_fixed, **kw: GuardResult(
            kind=GuardKind.DIVERSITY, passed=False, retry_axes=["radius"], details={"retry_variant": 2}
        ),
    )
    now = [0.0]
    monkeypatch.setattr(pipeline.time, "monotonic", lambda: now[0])

    def plan_tokens(*a, **kw):
        now[0] += 60  # 계획 1회 60초 → 남은 40초로는 다시 뽑기(계획 60초 + 안 하나)를 못 한다
        return _plan()

    monkeypatch.setattr(pipeline, "plan_tokens", plan_tokens)
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer(), time_limit_s=100)
    assert r.plan_rounds == 1 and r.skipped == ["plan_round"] and not r.timed_out
    assert len(r.variants) == 3


def test_clock_over_at_exact_deadline(monkeypatch):
    """Windows monotonic 해상도(15.6ms)에서 제한 0이면 같은 시각이 나온다 → 넘은 것으로 본다."""
    monkeypatch.setattr(pipeline.time, "monotonic", lambda: 100.0)
    assert pipeline._Clock(0).over


def test_redrawn_variant_gets_its_own_diagnosis_after(stages, monkeypatch):
    """#102 이후: 다시 뽑은 안은 새 진단, 다시 뽑지 않은 안은 직전 진단을 그대로 (수정 후 점수 #92-5)."""
    from worker.guards.regate import DIAGNOSIS_KEY

    calls = iter(range(1, 100))

    def regate(patched, selection):
        n = float(next(calls))  # 렌더·판정한 순서대로 1, 2, 3, ...
        d = Diagnosis(
            total_score=n, removable_score=0, pattern_count=0, pattern_level=PatternLevel.LOW, signals=[]
        )
        return GuardResult(
            kind=GuardKind.REGATE, passed=True, details={DIAGNOSIS_KEY: d.model_dump(mode="json")}
        )

    verdicts = iter([False, True])
    monkeypatch.setattr(pipeline, "regate", regate)
    monkeypatch.setattr(
        pipeline,
        "check_diversity",
        lambda vectors, color_fixed, **kw: (
            ok := next(verdicts),
            GuardResult(
                kind=GuardKind.DIVERSITY,
                passed=ok,
                retry_axes=[] if ok else ["radius"],
                details={} if ok else {"retry_variant": 2},
            ),
        )[1],
    )
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert [v.diagnosis_after.total_score for v in r.variants] == [1, 2, 4]


def _font_plan() -> TokenPlan:
    plan = _plan()
    bold = plan.variants[2].model_copy(
        update={
            "tokens": {**plan.variants[2].tokens, TokenRole.FONT_HEADING: "Gowun Dodum, sans-serif"},
            "causes": {
                **plan.variants[2].causes,
                TokenRole.FONT_HEADING: [Cause(type=CauseType.SIGNAL, id="S05")],
            },
        }
    )
    return plan.model_copy(update={"variants": [*plan.variants[:2], bold]})


def _font_sensitive(stages, monkeypatch):
    """글꼴이 들어간 패치는 보존 검증에서 떨어지는 가짜 단계."""
    monkeypatch.setattr(pipeline, "plan_tokens", lambda *a, **kw: _font_plan())
    monkeypatch.setattr(
        pipeline,
        "build_patch",
        lambda tree, original, variant, locks: CssPatch(
            css=":root{--font:x}" if TokenRole.FONT_HEADING in variant.tokens else ":root{--p:x}"
        ),
    )
    monkeypatch.setattr(
        pipeline,
        "check_preservation",
        lambda base, patched: GuardResult(kind=GuardKind.PRESERVATION, passed=not stages["font_patch"]),
    )


def test_font_variant_failing_preservation_is_rebuilt_without_font(stages, monkeypatch):
    """글꼴을 바꾼 안이 보존 검증에서 떨어지면 글꼴을 빼고 다시 만들어 보여 준다 (#118)."""
    renderer = FakeRenderer()
    state = {"font_patch": False}
    _font_sensitive(state, monkeypatch)
    orig_render = renderer.render

    def render(snapshot, patch=None):
        state["font_patch"] = bool(patch and "--font" in patch.css)
        return orig_render(snapshot, patch)

    renderer.render = render
    r = pipeline.restyle(SNAP, Selection(), renderer=renderer)
    bold = r.variants[2]
    assert bold.visible and bold.dropped_fonts == ["font.heading"]
    assert TokenRole.FONT_HEADING not in bold.variant.tokens
    assert all(v.dropped_fonts == [] for v in r.variants[:2])


def test_user_chosen_reference_font_is_never_dropped(stages, monkeypatch):
    renderer = FakeRenderer()
    state = {"font_patch": False}
    _font_sensitive(state, monkeypatch)
    orig_render = renderer.render

    def render(snapshot, patch=None):
        state["font_patch"] = bool(patch and "--font" in patch.css)
        return orig_render(snapshot, patch)

    renderer.render = render
    r = pipeline.restyle(
        SNAP, Selection(reference_attrs=[RefAttr.FONT], reference_strength=60), renderer=renderer
    )
    assert not r.variants[2].visible and r.variants[2].dropped_fonts == []
