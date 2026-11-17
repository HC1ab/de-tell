"""신호 검사기 공통 틀 (PRD 6.1, 14.5절). 담당: #10

검사기 하나 = 파일 하나 (sNN_이름.py). 아래처럼 함수 하나만 등록하면 diagnose()가 자동으로 부른다.

    @register("S01")
    def check(ctx: CheckContext) -> SignalResult:
        hits = [n for n in ctx.nodes() if ...]          # 잠근 요소는 ctx.nodes()에서 이미 빠져 있다
        return SignalResult(strength=len(hits) / total, selectors=[n.selector for n in hits], note="...")

- 입력: CheckContext (데스크톱·모바일 스타일 트리, signals.yaml의 params)
- 출력: SignalResult (강도 0~1, 근거 선택자, 한 줄 설명)
- 아직 구현하지 않은 검사기는 NotImplementedError를 던지면 점수 0, implemented=False로 처리된다
"""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import yaml

from common.settings import get_settings
from worker.collector.schema import StyleNode, StyleTree
from worker.contracts.diagnosis import (
    Diagnosis,
    FixGroup,
    Grade,
    PatternLevel,
    SignalResult,
    SignalScore,
)

CheckFn = Callable[["CheckContext"], SignalResult]
_REGISTRY: dict[str, CheckFn] = {}


def register(signal_id: str) -> Callable[[CheckFn], CheckFn]:
    def deco(fn: CheckFn) -> CheckFn:
        if signal_id in _REGISTRY:
            raise ValueError(f"{signal_id} 검사기가 두 번 등록됨")
        _REGISTRY[signal_id] = fn
        return fn

    return deco


def registry() -> dict[str, CheckFn]:
    """sNN_*.py 모듈을 모두 불러와 등록된 검사기를 돌려준다."""
    pkg = importlib.import_module("worker.signals")
    for mod in pkgutil.iter_modules(pkg.__path__):
        if mod.name[:1] == "s" and mod.name[1:3].isdigit():
            importlib.import_module(f"worker.signals.{mod.name}")
    return dict(_REGISTRY)


@cache
def load_config(path: Path | None = None) -> dict:
    p = path or get_settings().config_dir / "signals.yaml"
    with open(p, encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass
class CheckContext:
    tree: StyleTree  # 데스크톱(1440px). 판정은 기본적으로 이 트리로 한다
    mobile: StyleTree | None = None
    params: dict = field(default_factory=dict)  # signals.yaml의 해당 신호 params
    locked: list[str] = field(default_factory=list)  # 잠근 요소 선택자 (하위 요소도 제외)

    def __post_init__(self) -> None:
        self._locked_ids = _locked_ids(self.tree, self.locked)

    def nodes(self, *, visible_only: bool = True) -> Iterator[StyleNode]:
        """잠근 요소(와 그 하위)를 뺀 노드. 기본은 보이는 요소만."""
        for n in self.tree.nodes:
            if n.id in self._locked_ids or (visible_only and not n.visible):
                continue
            yield n

    def is_locked(self, node: StyleNode) -> bool:
        return node.id in self._locked_ids


def _locked_ids(tree: StyleTree, selectors: list[str]) -> set[int]:
    roots = {n.id for n in tree.nodes if n.selector in set(selectors)}
    out: set[int] = set()
    for n in tree.nodes:  # 문서 순서라 부모가 항상 먼저 나온다
        if n.id in roots or (n.parent is not None and n.parent in out):
            out.add(n.id)
    return out


def _level(count: int, levels: dict) -> PatternLevel:
    if count >= levels["high"]:
        return PatternLevel.HIGH
    if count >= levels["medium"]:
        return PatternLevel.MEDIUM
    return PatternLevel.LOW


def diagnose(
    tree: StyleTree,
    mobile: StyleTree | None = None,
    locked: list[str] | None = None,
    config: dict | None = None,
) -> Diagnosis:
    """모든 신호를 판정해 점수를 낸다. 점수 = Σ(배점 × 강도) / Σ배점 × 100 (S18 추가 시 103점 환산, 6.3절)."""
    cfg = config or load_config()
    checks = registry()
    scores: list[SignalScore] = []
    for sid, spec in cfg["signals"].items():
        ctx = CheckContext(tree=tree, mobile=mobile, params=spec.get("params") or {}, locked=locked or [])
        implemented = sid in checks
        result = SignalResult(strength=0)
        if implemented:
            try:
                result = checks[sid](ctx)
            except NotImplementedError:
                implemented = False
        strength = min(1.0, max(0.0, result.strength))
        scores.append(
            SignalScore(
                id=sid,
                name=spec["name"],
                area=spec["area"],
                grade=Grade(spec["grade"]),
                weight=spec["weight"],
                group=FixGroup(spec["group"]),
                strength=strength,
                score=spec["weight"] * strength,
                selectors=[s for s in result.selectors if s not in set(locked or [])],
                note=result.note,
                source=spec.get("source", ""),
                implemented=implemented,
            )
        )
    total_weight = sum(s.weight for s in scores) or 1
    scale = 100 / total_weight
    count = sum(1 for s in scores if s.strength > 0)
    return Diagnosis(
        total_score=round(sum(s.score for s in scores) * scale, 1),
        removable_score=round(sum(s.score for s in scores if s.group == FixGroup.REMOVABLE) * scale, 1),
        pattern_count=count,
        pattern_level=_level(count, cfg["pattern_levels"]),
        signals=scores,
    )
