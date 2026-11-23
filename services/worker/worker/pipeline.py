"""3안 생성 파이프라인 (PRD 5·8절, FR-12). 담당: #35

    진단 ─ 토큰 묶기 ─ (참고 반영) ─ 토큰 계획(3안) ─┬─ 안마다: 패치 ─ 규칙 ─ 렌더 ─ 보존 검증 ─ 재진단 게이트
                                                    │           (남은 P0 신호 규칙만 다시, 최대 3회)
                                                    └─ 3안 모아서: 다양성 ─ 클리셰 ─ (참고 가드)
                                                       실패하면 걸린 축만 다시 뽑아(retry_axes) 최대 3회

- 전체 3분 제한 (FR-12). 넘으면 그때까지 만든 결과와 남은 신호를 돌려준다 (8절 5단계)
- 보존 검증은 원본 수집이 아니라 같은 방식으로 렌더한 기준선과 비교한다 (#22)
- 각 단계 함수는 담당 이슈에서 구현한다. 여기는 순서·재시도·시간 제한만 책임진다
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from worker.collector.schema import StyleTree
from worker.collector.snapshot import Snapshot, ViewportCapture
from worker.contracts.diagnosis import Diagnosis
from worker.contracts.dna import StyleDna
from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.selection import RefAttr, Selection
from worker.contracts.style import StyleVector
from worker.contracts.tokens import CssPatch, TokenPlan, TokenRole, TokenSet, Variant
from worker.guards.cliche import check_cliche
from worker.guards.diversity import check_diversity, style_vector
from worker.guards.preserve import check_preservation
from worker.guards.reference import check_reference
from worker.guards.regate import DIAGNOSIS_KEY, regate
from worker.planner.plan import plan_tokens
from worker.reference.blend import blend
from worker.rules.apply import apply_rules
from worker.signals.base import diagnose
from worker.tokens.bind import bind_tokens
from worker.tokens.patch import build_patch

TIME_LIMIT_S = 180
MAX_FIX_ROUNDS = 3  # 재진단 게이트 보정
MAX_PLAN_ROUNDS = 3  # 다양성·클리셰 재추첨

Progress = Callable[[str, int], None]


@dataclass
class VariantResult:
    variant: Variant
    patch: CssPatch
    tokens: TokenSet
    guards: list[GuardResult] = field(default_factory=list)
    patched: dict[str, StyleTree] = field(default_factory=dict)  # 패치 적용 후 뷰포트별 트리
    captures: dict[str, ViewportCapture] = field(default_factory=dict)  # 미리보기 스크린샷 포함
    vector: StyleVector | None = None
    fix_rounds: int = 0
    diagnosis_after: Diagnosis | None = None

    @property
    def visible(self) -> bool:
        """보존 검증을 통과하지 못한 안은 화면에 보여 주지 않는다 (4절 원칙 2)."""
        return all(g.passed for g in self.guards if g.kind == GuardKind.PRESERVATION)

    def guard(self, kind: GuardKind) -> GuardResult | None:
        return next((g for g in self.guards if g.kind == kind), None)


@dataclass
class PipelineResult:
    variants: list[VariantResult]
    diagnosis: Diagnosis
    plan: TokenPlan
    plan_rounds: int
    timed_out: bool
    timings: dict[str, float] = field(default_factory=dict)  # 단계별 소요 시간(초), 튜닝 지표 '생성 시간'

    @property
    def remaining_signals(self) -> list[str]:
        """3회 보정 뒤에도 남은 신호 (화면에 이유와 함께 보여 줌)."""
        out: list[str] = []
        for v in self.variants:
            gate = v.guard(GuardKind.REGATE)
            if gate is not None:
                out += [s for s in gate.retry_signals if s not in out]
        return out


class _Clock:
    def __init__(self, limit_s: float) -> None:
        self.start = time.monotonic()
        self.deadline = self.start + limit_s
        self.timings: dict[str, float] = {}

    @property
    def over(self) -> bool:
        return time.monotonic() > self.deadline

    def lap(self, name: str, since: float) -> None:
        self.timings[name] = round(self.timings.get(name, 0.0) + time.monotonic() - since, 2)


def _fixed_axes(selection: Selection) -> list[str]:
    """사용자가 정해서 바꿀 수 없는 스타일 벡터 축 (다양성 재추첨에서 뺀다)."""
    axes: list[str] = []
    if selection.color_fixed:  # 색 잠금·메인 색 입력·참고 색 반영
        axes += ["accent_hue", "temperature"]
    if RefAttr.FONT in selection.reference_attrs:
        axes.append("font_class")
    if RefAttr.SHAPE in selection.reference_attrs:
        axes += ["radius", "shadow"]
    return axes


def _accent_colors(results: list[VariantResult]) -> list[str] | None:
    """안별 강조색 (강조 토큰, 없으면 주색). 하나라도 없으면 None → 다양성 검사가 색차 검사를 건너뛴다."""
    colors = []
    for r in results:
        tok = r.tokens.tokens.get(TokenRole.ACCENT) or r.tokens.tokens.get(TokenRole.PRIMARY)
        if tok is None:
            return None
        colors.append(tok.value)
    return colors


def _apply_variant(original: TokenSet, variant: Variant) -> TokenSet:
    tokens = {role: t.model_copy() for role, t in original.tokens.items()}
    for role, value in variant.tokens.items():
        if role in tokens and not tokens[role].locked:
            tokens[role] = tokens[role].model_copy(update={"value": value})
    return TokenSet(tokens=tokens)


def _build_variant(
    renderer,
    snapshot: Snapshot,
    baseline: dict[str, StyleTree],
    desktop: StyleTree,
    original: TokenSet,
    diagnosis: Diagnosis,
    selection: Selection,
    variant: Variant,
    clock: _Clock,
) -> VariantResult:
    t = time.monotonic()
    patch = build_patch(desktop, original, variant, selection.locks)
    patch = apply_rules(desktop, diagnosis, patch, selection)
    clock.lap("patch", t)
    res = VariantResult(variant=variant, patch=patch, tokens=_apply_variant(original, variant))

    for round_ in range(1, MAX_FIX_ROUNDS + 1):
        t = time.monotonic()
        res.captures = renderer.render(snapshot, res.patch)
        res.patched = {name: cap.tree for name, cap in res.captures.items()}
        clock.lap("render", t)

        t = time.monotonic()
        preserve = check_preservation(baseline, res.patched)
        gate = regate(res.patched, selection)
        # 수정 후 점수(#92-5): 게이트가 같은 검사기로 다시 판정한 결과. guard_checks에는 남기지 않는다
        after = gate.details.pop(DIAGNOSIS_KEY, None)
        res.diagnosis_after = Diagnosis.model_validate(after) if after else None
        clock.lap("guards", t)
        res.guards = [preserve, gate]
        res.fix_rounds = round_
        if gate.passed or not gate.retry_signals or clock.over:
            break
        # 남은 '없앨 수 있는' P0 신호의 규칙만 다시 적용 (8절 5단계)
        t = time.monotonic()
        res.patch = apply_rules(desktop, diagnosis, res.patch, selection, only=set(gate.retry_signals))
        clock.lap("patch", t)
    return res


def restyle(
    snapshot: Snapshot,
    selection: Selection,
    *,
    renderer,
    dna: StyleDna | None = None,
    reference_snapshot: Snapshot | None = None,
    time_limit_s: float = TIME_LIMIT_S,
    progress: Progress | None = None,
) -> PipelineResult:
    """3안을 만든다. renderer는 worker.collector.render.Renderer (with 블록 안에서 넘긴다)."""
    report = progress or (lambda step, pct: None)
    clock = _Clock(time_limit_s)
    desktop = snapshot.captures["desktop"].tree
    mobile = snapshot.captures["mobile"].tree if "mobile" in snapshot.captures else None

    report("진단 중", 5)
    t = time.monotonic()
    diagnosis = diagnose(desktop, mobile, locked=selection.locks.selectors)
    original = bind_tokens(desktop, selection.locks)
    if dna is not None:
        blend(original, dna, selection)  # TODO(#41): 고정 토큰을 plan_tokens에 넘기기 (blend_variants와 맞춤)
    clock.lap("diagnose", t)

    report("기준선 렌더 중", 15)
    t = time.monotonic()
    baseline = {name: cap.tree for name, cap in renderer.render(snapshot).items()}
    clock.lap("render", t)

    retry_axes: list[str] | None = None
    fixed_axes = _fixed_axes(selection)
    results: list[VariantResult] = []
    plan: TokenPlan | None = None
    rounds = 0
    for rounds in range(1, MAX_PLAN_ROUNDS + 1):
        report("3안 계획 중" if rounds == 1 else f"다시 뽑는 중 ({rounds}회차)", 20 + 25 * (rounds - 1))
        t = time.monotonic()
        plan = plan_tokens(diagnosis, selection, original, dna, retry_axes=retry_axes)
        clock.lap("plan", t)

        results = []
        for i, variant in enumerate(plan.variants):
            report(
                f"{i + 1}안 만드는 중", 30 + 25 * (rounds - 1) + i * 5
            )  # 회차마다 25씩: 진행률이 뒤로 가지 않게
            results.append(
                _build_variant(
                    renderer, snapshot, baseline, desktop, original, diagnosis, selection, variant, clock
                )
            )
            if clock.over:
                break

        # 3안 전체 검사
        t = time.monotonic()
        for r in results:
            r.vector = style_vector(r.tokens)
        diversity = check_diversity(
            [r.vector for r in results],
            selection.color_fixed,
            accent_colors=_accent_colors(results),  # 기본 규칙의 강조색 CIEDE2000 ≥ 20 검사 (11절)
            fixed_axes=fixed_axes,  # 사용자가 정한 축은 다시 뽑지 않는다
            # TODO(#41): 세 속성을 모두 고르면 blend_variants의 안별 쌓기 수를 stack_counts로
        )
        failed_axes = list(diversity.retry_axes)
        for r in results:
            cliche = check_cliche(r.tokens, selection)
            r.guards += [diversity, cliche]
            failed_axes += [a for a in cliche.retry_axes if a not in failed_axes]
            if dna is not None:
                ref_tree = reference_snapshot.captures["desktop"].tree if reference_snapshot else None
                r.guards.append(check_reference(r.vector, dna, r.patched, ref_tree))
        clock.lap("guards", t)

        if not failed_axes or clock.over:
            break
        retry_axes = failed_axes  # 걸린 축만 다시 뽑는다 (사용자가 고른 값은 planner가 유지)

    report("정리 중", 95)
    assert plan is not None
    return PipelineResult(
        variants=results,
        diagnosis=diagnosis,
        plan=plan,
        plan_rounds=rounds,
        timed_out=clock.over,
        timings=clock.timings | {"total": round(time.monotonic() - clock.start, 2)},
    )
