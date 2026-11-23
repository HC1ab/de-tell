"""eval/embed_pilot.py 순수 함수 (#24). torch 없이 돈다."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "embed_pilot", Path(__file__).resolve().parents[1] / "eval" / "embed_pilot.py"
)
ep = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ep)


def test_ai_ratio_excludes_self_and_uses_k_nearest():
    refs = [
        ("me", True, [1.0, 0.0]),
        ("a1", True, [0.99, 0.14]),
        ("a2", True, [0.98, 0.2]),
        ("d1", False, [0.97, 0.24]),
        ("d2", False, [0.0, 1.0]),
    ]
    assert ep.ai_ratio([1.0, 0.0], refs, exclude="me", k=3) == 2 / 3
    assert ep.ai_ratio([1.0, 0.0], refs, exclude="me", k=1) == 1


def test_auc():
    assert ep.auc([0.9, 0.8], [0.1, 0.2]) == 1
    assert ep.auc([0.5], [0.5]) == 0.5
    assert ep.auc([0.1], [0.9]) == 0
