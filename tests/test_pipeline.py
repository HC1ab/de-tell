"""3안 생성 파이프라인 흐름 (#35). 단계 함수는 가짜로 바꿔 끼우고 순서·재시도·시간 제한만 본다."""

from __future__ import annotations

import pytest

from worker import pipeline
from worker.collector.schema import DESKTOP, MOBILE, BBox, PageInfo, StyleNode, StyleTree
from worker.collector.snapshot import Snapshot, ViewportCapture
from worker.contracts.diagnosis import Diagnosis, PatternLevel
from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.selection import Locks, Selection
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

    def plan_tokens(diagnosis, selection, original, dna=None, retry_axes=None):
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
    """HC1ab의 실제 style_vector·check_diversity(#42)와 연결: 강조색이 거의 같으면 다시 뽑는다."""
    from worker.guards import diversity

    monkeypatch.setattr(pipeline, "style_vector", diversity.style_vector)
    monkeypatch.setattr(pipeline, "check_diversity", diversity.check_diversity)
    plans = iter([_plan(("#1f6f5c", "#1f6f5d", "#1f6f5e")), _plan(("#1f6f5c", "#c2410c", "#1d4ed8"))])
    calls = []

    def plan_tokens(diagnosis, selection, original, dna=None, retry_axes=None):
        calls.append(retry_axes)
        return next(plans)

    monkeypatch.setattr(pipeline, "plan_tokens", plan_tokens)
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert calls[0] is None and calls[1]  # 1회차는 거의 같은 초록 3개 → 걸린 축으로 다시 뽑음
    first = r.variants[0].guard(GuardKind.DIVERSITY)
    assert r.plan_rounds == 2 and first.details["rule"] == "basic"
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
