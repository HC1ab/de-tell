"""재진단 게이트 (#37). 검사기는 가짜로 바꿔 끼워 게이트 판단만 본다."""

import pytest

from worker.collector.schema import DESKTOP, BBox, PageInfo, StyleNode, StyleTree
from worker.contracts.diagnosis import SignalResult
from worker.contracts.guards import GuardKind
from worker.contracts.selection import Locks, Selection
from worker.guards.regate import regate
from worker.signals import base


def _tree() -> StyleTree:
    page = PageInfo(
        url="t", final_url="t", title="", lang="ko", viewport=DESKTOP, doc_width=1, doc_height=1,
        root_vars={}, fonts=[], stylesheets=[],
    )  # fmt: skip
    nodes = [
        StyleNode(id=0, parent=None, depth=0, tag="html", selector="html", bbox=BBox(x=0, y=0, w=1, h=1), visible=True),
        StyleNode(id=1, parent=0, depth=1, tag="div", selector="#hero", bbox=BBox(x=0, y=0, w=1, h=1), visible=True),
    ]  # fmt: skip
    return StyleTree(page=page, nodes=nodes)


@pytest.fixture
def fake(monkeypatch):
    """fake({"S01": 1.0}) → 해당 강도를 내는 가짜 검사기. 근거는 #hero (잠그면 빠짐)."""

    def install(strengths: dict[str, float]):
        def make(v):
            def check(ctx):
                hit = any(n.selector == "#hero" for n in ctx.nodes())
                return SignalResult(strength=v if hit else 0, selectors=["#hero"] if hit else [])

            return check

        monkeypatch.setattr(base, "registry", lambda: {sid: make(v) for sid, v in strengths.items()})

    return install


def test_clean_patch_passes(fake):
    fake({"S03": 1.0, "S17": 1.0})  # P1·제안만은 게이트 대상 아님
    r = regate({"desktop": _tree()}, Selection())
    assert r.kind == GuardKind.REGATE and r.passed and r.retry_signals == []
    assert set(r.details["remaining"]) == {"S03", "S17"}


def test_removable_p0_left_triggers_retry(fake):
    fake({"S01": 1.0, "S02": 0.5, "S05": 1.0, "S09": 0.5, "S06": 1.0})
    r = regate({"desktop": _tree()}, Selection())
    assert not r.passed
    assert r.retry_signals == ["S01", "S02", "S05", "S09"]
    assert len(r.reasons) == 4


def test_s10_only_checks_mitigation(fake):
    fake({"S10": 0.5})
    assert regate({"desktop": _tree()}, Selection()).passed
    fake({"S10": 1.0})
    assert regate({"desktop": _tree()}, Selection()).retry_signals == ["S10"]


def test_locked_elements_are_not_gated(fake):
    fake({"S09": 1.0})
    r = regate({"desktop": _tree()}, Selection(locks=Locks(selectors=["#hero"])))
    assert r.passed


def test_locked_purple_color_is_mitigated_not_retried(fake):
    fake({"S01": 1.0, "S02": 1.0})
    r = regate({"desktop": _tree()}, Selection(locks=Locks(colors=["#6d28d9"])))
    assert r.retry_signals == ["S02"]
    assert any("잠근 색" in x for x in r.reasons)


def test_locked_non_purple_color_does_not_skip_s01(fake):
    fake({"S01": 1.0})
    r = regate({"desktop": _tree()}, Selection(locks=Locks(colors=["#d97706"])))
    assert r.retry_signals == ["S01"]


def test_regate_carries_full_diagnosis(fake):
    from worker.contracts.diagnosis import Diagnosis
    from worker.guards.regate import DIAGNOSIS_KEY

    fake({"S01": 1.0, "S17": 1.0})
    r = regate({"desktop": _tree()}, Selection())
    d = Diagnosis.model_validate(r.details[DIAGNOSIS_KEY])
    assert d.total_score == r.details["total_score"] and len(d.signals) == 17
