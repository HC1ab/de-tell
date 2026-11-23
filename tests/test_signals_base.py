import pytest
import yaml

from common.settings import get_settings
from worker.collector.schema import DESKTOP, BBox, PageInfo, StyleNode, StyleTree
from worker.contracts.diagnosis import PatternLevel, SignalResult
from worker.signals import base
from worker.signals.base import CheckContext, diagnose, load_config, registry


def _tree(selectors: list[tuple[str, int | None]]) -> StyleTree:
    nodes = [
        StyleNode(
            id=i, parent=p, depth=0, tag="div", selector=s, bbox=BBox(x=0, y=0, w=10, h=10), visible=True
        )
        for i, (s, p) in enumerate(selectors)
    ]
    page = PageInfo(
        url="t", final_url="t", title="", lang="", viewport=DESKTOP, doc_width=1, doc_height=1,
        root_vars={}, fonts=[], stylesheets=[],
    )  # fmt: skip
    return StyleTree(page=page, nodes=nodes)


def test_config_matches_prd():
    cfg = yaml.safe_load((get_settings().config_dir / "signals.yaml").read_text(encoding="utf-8"))
    sig = cfg["signals"]
    assert list(sig) == [f"S{i:02d}" for i in range(1, 18)]
    assert sum(s["weight"] for s in sig.values()) == 100  # 6.1절: 배점 합 100
    assert sum(s["weight"] for s in sig.values() if s["group"] == "removable") == 81
    assert sum(s["weight"] for s in sig.values() if s["group"] == "mitigate") == 14
    assert sum(s["weight"] for s in sig.values() if s["group"] == "suggest") == 5


def test_every_signal_has_one_checker_file():
    assert set(registry()) == set(load_config()["signals"])


def test_unimplemented_checkers_score_zero(monkeypatch):
    def todo(ctx):
        raise NotImplementedError

    monkeypatch.setattr(base, "registry", lambda: {sid: todo for sid in load_config()["signals"]})
    d = diagnose(_tree([("html", None)]))
    assert d.total_score == 0 and d.pattern_level == PatternLevel.LOW
    assert not any(s.implemented for s in d.signals)


def test_prd_example_score(monkeypatch):
    """6.1절 계산 예시: 50점, 패턴 7개 '높음', 없앨 수 있는 점수 39점."""
    strengths = {"S01": 1, "S02": 0.5, "S05": 1, "S09": 1, "S10": 1, "S12": 1, "S17": 0.6}
    fakes = {
        sid: (lambda s: lambda ctx: SignalResult(strength=s))(strengths.get(sid, 0))
        for sid in load_config()["signals"]
    }
    monkeypatch.setattr(base, "registry", lambda: fakes)
    d = diagnose(_tree([("html", None)]))
    assert d.total_score == 50
    assert d.removable_score == 39
    assert d.pattern_count == 7 and d.pattern_level == PatternLevel.HIGH


def test_locked_nodes_and_descendants_excluded():
    tree = _tree([("html", None), ("#hero", 0), ("#hero > h1", 1), ("#cards", 0)])
    ctx = CheckContext(tree=tree, locked=["#hero"])
    assert [n.selector for n in ctx.nodes()] == ["html", "#cards"]


def test_strength_is_clamped(monkeypatch):
    fakes = {
        sid: (lambda ctx: SignalResult.model_construct(strength=3.0, selectors=[], note=""))
        for sid in ["S01"]
    }
    monkeypatch.setattr(base, "registry", lambda: fakes)
    d = diagnose(_tree([("html", None)]))
    s01 = next(s for s in d.signals if s.id == "S01")
    assert s01.strength == 1 and s01.score == 10


def test_signal_result_validates_range():
    with pytest.raises(ValueError):
        SignalResult(strength=1.5)


def test_weak_traces_do_not_count_as_patterns(monkeypatch):
    """강도 0.1 이하 흔적은 점수에는 들어가도 패턴 개수에는 세지 않는다 (#23)."""
    strengths = {"S02": 0.01, "S03": 0.05, "S16": 0.1, "S17": 0.04, "S09": 1.0}
    fakes = {
        sid: (lambda s: lambda ctx: SignalResult(strength=s))(strengths.get(sid, 0))
        for sid in load_config()["signals"]
    }
    monkeypatch.setattr(base, "registry", lambda: fakes)
    d = diagnose(_tree([("html", None)]))
    assert d.pattern_count == 1 and d.pattern_level == PatternLevel.LOW
    assert d.total_score > 8  # 점수에는 그대로 들어간다
