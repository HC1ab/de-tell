"""3안 생성 파이프라인 (PRD 5·8절, FR-12). 담당: #35, 흐름·규칙 확정: #92

    진단 ─ 토큰 묶기 ─ (참고 반영 blend) ─ 토큰 계획(3안) ─┬─ 안마다: 패치 ─ 규칙 ─ 렌더 ─ 보존 검증 ─ 재진단 게이트
                                                          │           (남은 P0 신호 규칙만 다시, 최대 3회)
                                                          └─ 3안 모아서: 다양성 ─ 클리셰 ─ (참고 가드)
                                                             실패한 안만 다시 뽑아 최대 3회

- 각 단계 함수는 담당 이슈에서 구현한다. 여기는 순서·재시도·숨김·시간 제한만 책임진다
- 보존 검증은 원본 수집이 아니라 같은 방식으로 렌더한 기준선과 비교한다 (#22)

## 단계 계약 (#92-1)
- `bind_tokens(tree, locks) → TokenSet`, `build_patch(tree, original, variant, locks) → CssPatch` (#25)
- `blend_variants(original, dna, selection) → list[BlendVariant]` (#41): 안별 고정 토큰·쌓기 수·원본 유지율·참고 반영률
- `plan_tokens(diagnosis, selection, original, dna, retry_axes, *, fixed, previous, retry_variants) → TokenPlan` (#26)
  - `fixed`: 안별(순서대로) 고정 토큰 값. planner는 바꾸지 않는다. 파이프라인이 한 번 더 덮어써서 보장한다
  - `previous`·`retry_variants`: 다시 뽑기일 때 직전 계획과 다시 뽑을 안 번호(0부터). planner는 3안을 모두 돌려주되
    `retry_variants`가 아닌 안은 직전 것을 그대로 둔다 (파이프라인이 직전 안으로 덮어써서 보장).
    남은 안과 달라지도록 `retry_axes` 축을 벌린다
- `apply_rules(tree, diagnosis, patch, selection, only) → CssPatch` (#38)
- `check_diversity(vectors, color_fixed, *, accent_colors, fixed_axes, stack_counts)` (#42)
- `check_reference(vector, dna, patched, reference_tree, *, original, preservation, strength)` (#44)

## 재생성·숨김 규칙 (#92-2)
- 다양성 실패: 가드가 고른 한 안(`details.retry_variant`)만 다시 뽑는다. 1안(보수적)은 되도록 유지된다.
  가드가 안을 고르지 않으면 3안 모두
- 클리셰 실패: 걸린 안만 다시 뽑는다. 축은 다양성·클리셰의 `retry_axes`를 합친다
- 참고 가드 실패: 그 안의 반영 강도를 한 단계 낮춰(90→60→30, `details.lower_strength_to`) blend부터 다시 하고
  그 안만 다시 뽑는다. 30%에서도 미달(`details.hide`)이거나 회차·시간이 다 떨어져도 미달이면 숨긴다 (복제 위험)
- 다시 뽑지 않은 안은 다시 렌더하지 않는다 (시간 절약). 다양성은 매 회차 3안 전체로 다시 본다
- `visible` = 보존 검증 통과 그리고 (참고 디자인을 썼다면) 참고 가드 통과.
  다양성·클리셰는 회차가 다 떨어지면 실패한 채로 보여 준다 (이유는 guard_checks에 남는다)

## 가드에 넘기는 값 (#92-3)
- 다양성: 안별 강조색, 사용자가 고정한 축, (세 속성을 모두 고르면) blend의 안별 쌓기 수
- 참고 가드: 기준선 트리(original), 같은 안의 보존 결과, 그 안의 현재 반영 강도, 참고 페이지 트리.
  참고 페이지 트리는 저장하지 않고 생성 작업에서 URL 참고일 때만 데스크톱을 다시 수집한다 (tasks.restyle_project).
  스크린샷 참고나 다시 수집 실패면 None → 에셋·배치 검사 없이 스타일 거리만 본다

## 시간 예산 (#92-4, config/pipeline.yaml)
- 최악: 계획 3회 × 3안 × 보정 3회 = 렌더 27회. 다시 뽑기를 실패한 안만 하므로 보통 렌더 3~9회 + 1~3회
- 줄이는 순서: 재진단 보정 추가 회차 → 다시 뽑기 회차. 1회차 3안은 줄이지 않는다
- 제한을 넘으면 그때까지 만든 결과와 남은 신호를 돌려준다 (8절 5단계)

## 결과 (#92-5)
- 안마다 수정 후 진단(`diagnosis_after`), 참고 반영 지표(`reference`: 강도·쌓기 수·원본 유지율·참고 반영률(FR-26)·
  참고와 다른 축 수(FR-18)). 참고 지표는 참고 가드 결과 details에도 넣어 guard_checks에 함께 저장한다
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
from worker.contracts.tokens import Cause, CauseType, CssPatch, TokenPlan, TokenRole, TokenSet, Variant
from worker.guards.cliche import check_cliche
from worker.guards.diversity import check_diversity, style_vector
from worker.guards.preserve import check_preservation
from worker.guards.reference import check_reference
from worker.guards.regate import DIAGNOSIS_KEY, regate
from worker.planner.plan import plan_tokens
from worker.reference.blend import BlendVariant, blend_variants
from worker.rules.apply import apply_rules
from worker.signals.base import diagnose
from worker.tokens.bind import bind_tokens
from worker.tokens.patch import build_patch
from worker.utils.config import load_yaml

_CFG = load_yaml("pipeline.yaml")
TIME_LIMIT_S: float = _CFG["time_limit_s"]
MAX_FIX_ROUNDS: int = _CFG["max_fix_rounds"]  # 재진단 게이트 보정
MAX_PLAN_ROUNDS: int = _CFG["max_plan_rounds"]  # 다양성·클리셰·참고 가드 다시 뽑기
ESTIMATE_S: dict[str, float] = _CFG["estimate_s"]

Progress = Callable[[str, int], None]

# 남겨 둘 가드 (안을 다시 렌더하지 않으면 그대로 유효한 것)
_PER_BUILD = (GuardKind.PRESERVATION, GuardKind.REGATE)


@dataclass
class ReferenceMetrics:
    """참고 반영 화면 표시값 (FR-18·26)."""

    strength: int | None  # 이 안에 최종 적용한 반영 강도 (낮췄으면 낮춘 값)
    stack: int  # 반영한 속성 수
    retention: float  # 원본 유지율 0~1
    reflection: float  # 참고 반영률 0~1
    different_axes: int | None = None  # 참고 DNA와 다른 스타일 축 수

    def as_dict(self) -> dict:
        return {
            "strength": self.strength,
            "stack": self.stack,
            "retention": self.retention,
            "reflection": self.reflection,
            "different_axes": self.different_axes,
        }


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
    dropped_fonts: list[str] = field(default_factory=list)  # 보존 검증을 통과시키려고 뺀 글꼴 토큰 (#118)
    reference: ReferenceMetrics | None = None
    plan_round: int = 1  # 이 안을 마지막으로 뽑은 회차

    @property
    def visible(self) -> bool:
        """보존 검증을 통과하지 못했거나 참고 디자인을 베낀 안은 보여 주지 않는다 (4절 원칙 2, 10.2절)."""
        return all(g.passed for g in self.guards if g.kind in (GuardKind.PRESERVATION, GuardKind.REFERENCE))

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
    skipped: list[str] = field(default_factory=list)  # 시간이 모자라 줄인 일 ('fix_round'·'plan_round')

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
        self._samples: dict[str, list[float]] = {}
        self.skipped: list[str] = []

    @property
    def over(self) -> bool:
        # >=: Windows는 monotonic 해상도가 15.6ms라 제한 0이면 '같은 시각'이 나온다
        return time.monotonic() >= self.deadline

    @property
    def remaining(self) -> float:
        return self.deadline - time.monotonic()

    def lap(self, name: str, since: float) -> float:
        took = time.monotonic() - since
        self.timings[name] = round(self.timings.get(name, 0.0) + took, 2)
        return took

    def sample(self, kind: str, seconds: float) -> None:
        """예산 추정용 측정값 (plan·render·variant)."""
        self._samples.setdefault(kind, []).append(seconds)

    def estimate(self, kind: str) -> float:
        xs = self._samples.get(kind)
        return sum(xs) / len(xs) if xs else ESTIMATE_S[kind]

    def can_afford(self, seconds: float, what: str) -> bool:
        if self.remaining >= seconds:
            return True
        self.skipped.append(what)
        return False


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


def _stack_counts(selection: Selection, blends: list[BlendVariant] | None) -> list[int] | None:
    """세 속성을 모두 고르면 안별 쌓기 수가 다르다 (10.2절 '3안 구성'). 그 외에는 다양성에 넘기지 않는다."""
    if not blends or len(selection.reference_attrs) < 3:
        return None
    return [b.stack for b in blends]


def _apply_variant(original: TokenSet, variant: Variant) -> TokenSet:
    tokens = {role: t.model_copy() for role, t in original.tokens.items()}
    for role, value in variant.tokens.items():
        if role in tokens and not tokens[role].locked:
            tokens[role] = tokens[role].model_copy(update={"value": value})
    return TokenSet(tokens=tokens)


def _with_fixed(variant: Variant, fixed: dict[TokenRole, str] | None, attrs: list[RefAttr]) -> Variant:
    """참고 반영 고정 값을 덮어쓴다. 원인은 사용자 선택(reference.<속성>)."""
    if not fixed:
        return variant
    cause = [Cause(type=CauseType.USER_CHOICE, id=f"reference.{a.value}") for a in attrs]
    tokens = dict(variant.tokens) | fixed
    causes = dict(variant.causes) | {role: cause for role in fixed}
    return variant.model_copy(update={"tokens": tokens, "causes": causes})


def _merge_plan(
    plan: TokenPlan,
    previous: TokenPlan | None,
    retry: set[int] | None,
    blends: list[BlendVariant] | None,
) -> TokenPlan:
    """다시 뽑지 않은 안은 직전 것으로, 참고 고정 값은 blend 값으로 덮어써서 계약을 보장한다."""
    variants = list(plan.variants)
    if previous is not None and retry is not None:
        variants = [
            variants[i] if (i in retry and i < len(variants)) else prev
            for i, prev in enumerate(previous.variants)
        ]
    if blends:
        variants = [
            _with_fixed(v, blends[i].tokens, blends[i].attrs) if i < len(blends) else v
            for i, v in enumerate(variants)
        ]
    return plan.model_copy(update={"variants": variants})


_FONT_ROLES = (TokenRole.FONT_HEADING, TokenRole.FONT_BODY)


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
    reserve_s: float = 0.0,
) -> VariantResult:
    """한 안을 만든다. 글꼴을 바꾼 안이 보존 검증에서 떨어지면 글꼴만 빼고 한 번 더 만든다 (#118).

    글꼴을 바꾸면 줄바꿈이 달라져 섹션 위치가 움직인다. 실제 웹 글꼴로 제목 글꼴만 바꿔 본 16건 중 5건이 떨어졌고,
    어느 글꼴이 안전한지는 폭만으로 정해지지 않았다. 안을 숨기는 것보다 글꼴을 빼고 보여 주는 편이 낫다.
    사용자가 참고 글꼴을 골랐으면(고정 토큰) 그 선택을 바꾸지 않는다."""
    res = _build_once(
        renderer, snapshot, baseline, desktop, original, diagnosis, selection, variant, clock, reserve_s
    )
    fonts = [r for r in _FONT_ROLES if r in variant.tokens]
    preserve = res.guard(GuardKind.PRESERVATION)
    if (
        not fonts
        or preserve is None
        or preserve.passed
        or RefAttr.FONT in selection.reference_attrs
        or clock.over
        or not clock.can_afford(clock.estimate("variant"), "font_fallback")
    ):
        return res
    plain = variant.model_copy(
        update={
            "tokens": {k: v for k, v in variant.tokens.items() if k not in fonts},
            "causes": {k: v for k, v in variant.causes.items() if k not in fonts},
        }
    )
    if not plain.tokens:
        return res
    retry = _build_once(
        renderer, snapshot, baseline, desktop, original, diagnosis, selection, plain, clock, reserve_s
    )
    again = retry.guard(GuardKind.PRESERVATION)
    if again is None or not again.passed:
        return res
    retry.dropped_fonts = [r.value for r in fonts]
    return retry


def _build_once(
    renderer,
    snapshot: Snapshot,
    baseline: dict[str, StyleTree],
    desktop: StyleTree,
    original: TokenSet,
    diagnosis: Diagnosis,
    selection: Selection,
    variant: Variant,
    clock: _Clock,
    reserve_s: float = 0.0,
) -> VariantResult:
    """reserve_s: 이번 회차에 아직 만들 안들의 1회차 시간. 보정 회차는 이 시간을 남길 수 있을 때만 돈다."""
    start = t = time.monotonic()
    patch = build_patch(desktop, original, variant, selection.locks)
    patch = apply_rules(desktop, diagnosis, patch, selection)
    clock.lap("patch", t)
    res = VariantResult(variant=variant, patch=patch, tokens=_apply_variant(original, variant))

    for round_ in range(1, MAX_FIX_ROUNDS + 1):
        t = time.monotonic()
        res.captures = renderer.render(snapshot, res.patch)
        res.patched = {name: cap.tree for name, cap in res.captures.items()}
        rendered = clock.lap("render", t)

        t = time.monotonic()
        preserve = check_preservation(baseline, res.patched)
        gate = regate(res.patched, selection)
        # 수정 후 점수(#92-5): 게이트가 같은 검사기로 다시 판정한 결과. guard_checks에는 남기지 않는다
        after = gate.details.pop(DIAGNOSIS_KEY, None)
        res.diagnosis_after = Diagnosis.model_validate(after) if after else None
        clock.sample("render", rendered + clock.lap("guards", t))
        if round_ == 1:
            clock.sample("variant", time.monotonic() - start)
        res.guards = [preserve, gate]
        res.fix_rounds = round_
        if gate.passed or not gate.retry_signals or clock.over or round_ == MAX_FIX_ROUNDS:
            break
        # 시간 예산 1순위로 줄이는 일: 보정 추가 회차 (남은 안의 1회차를 먼저 확보)
        if not clock.can_afford(reserve_s + clock.estimate("render"), "fix_round"):
            break
        # 남은 '없앨 수 있는' P0 신호의 규칙만 다시 적용 (8절 5단계)
        t = time.monotonic()
        res.patch = apply_rules(desktop, diagnosis, res.patch, selection, only=set(gate.retry_signals))
        clock.lap("patch", t)
    return res


def _blend(original: TokenSet, dna: StyleDna, selection: Selection, strengths: list[int | None]):
    """안별 강도로 blend. 강도를 낮춘 안이 있으면 그 강도로 다시 계산한 값을 쓴다."""
    base = blend_variants(original, dna, selection)
    out = list(base)
    for i, s in enumerate(strengths):
        if i < len(out) and s != selection.reference_strength:
            out[i] = blend_variants(original, dna, selection.model_copy(update={"reference_strength": s}))[i]
    return out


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
    ref_tree = reference_snapshot.captures["desktop"].tree if reference_snapshot else None

    report("진단 중", 5)
    t = time.monotonic()
    diagnosis = diagnose(desktop, mobile, locked=selection.locks.selectors)
    original = bind_tokens(desktop, selection.locks)
    strengths: list[int | None] = [selection.reference_strength] * 3
    blends = _blend(original, dna, selection, strengths) if dna is not None else None
    clock.lap("diagnose", t)

    report("기준선 렌더 중", 15)
    t = time.monotonic()
    baseline = {name: cap.tree for name, cap in renderer.render(snapshot).items()}
    clock.lap("render", t)

    fixed_axes = _fixed_axes(selection)
    retry_axes: list[str] | None = None
    retry: set[int] | None = None  # None = 3안 모두
    results: list[VariantResult] = []
    plan: TokenPlan | None = None
    rounds = 0
    for rounds in range(1, MAX_PLAN_ROUNDS + 1):
        report("3안 계획 중" if rounds == 1 else f"다시 뽑는 중 ({rounds}회차)", 20 + 25 * (rounds - 1))
        t = time.monotonic()
        new = plan_tokens(
            diagnosis, selection, original, dna, retry_axes=retry_axes,
            fixed=[b.tokens for b in blends] if blends else None,
            previous=plan, retry_variants=sorted(retry) if retry is not None else None,
        )  # fmt: skip
        clock.sample("plan", clock.lap("plan", t))
        plan = _merge_plan(new, plan, retry, blends)

        todo = [i for i in range(len(plan.variants)) if retry is None or i in retry]
        for n, i in enumerate(todo):
            # 회차마다 25씩: 진행률이 뒤로 가지 않게
            report(f"{i + 1}안 만드는 중", 30 + 25 * (rounds - 1) + n * 5)
            built = _build_variant(
                renderer, snapshot, baseline, desktop, original, diagnosis, selection, plan.variants[i], clock,
                reserve_s=clock.estimate("variant") * (len(todo) - n - 1),
            )  # fmt: skip
            built.plan_round = rounds
            if i < len(results):
                results[i] = built
            else:
                results.append(built)
            if clock.over:
                break

        # 3안 전체 검사 (다시 뽑지 않은 안도 다양성은 새 조합으로 다시 본다)
        t = time.monotonic()
        for r in results:
            r.vector = style_vector(r.tokens)
            r.guards = [g for g in r.guards if g.kind in _PER_BUILD]
        diversity = check_diversity(
            [r.vector for r in results],
            selection.color_fixed,
            accent_colors=_accent_colors(results),  # 기본 규칙의 강조색 CIEDE2000 ≥ 20 검사 (11절)
            fixed_axes=fixed_axes,  # 사용자가 정한 축은 다시 뽑지 않는다
            stack_counts=_stack_counts(selection, blends),
        )
        retry_next: set[int] = set()
        failed_axes = list(diversity.retry_axes)
        if not diversity.passed and diversity.retry_axes:
            # 다시 뽑을 축이 없으면(전부 사용자가 정한 축) 다시 뽑아도 달라질 게 없다. 실패는 기록에 남기고 회차를 아낀다 (#117)
            target = diversity.details.get("retry_variant")
            retry_next |= {target} if isinstance(target, int) else set(range(len(results)))
        for i, r in enumerate(results):
            cliche = check_cliche(r.tokens, selection)
            r.guards += [diversity, cliche]
            if not cliche.passed:
                retry_next.add(i)
                failed_axes += [a for a in cliche.retry_axes if a not in failed_axes]
            if dna is not None and blends is not None:
                ref = check_reference(
                    r.vector, dna, r.patched, ref_tree,
                    original=baseline, preservation=r.guard(GuardKind.PRESERVATION), strength=strengths[i],
                )  # fmt: skip
                b = blends[i]
                r.reference = ReferenceMetrics(
                    strength=strengths[i], stack=b.stack, retention=b.retention, reflection=b.reflection,
                    different_axes=ref.details.get("different_axes_count"),
                )  # fmt: skip
                ref.details["metrics"] = r.reference.as_dict()
                r.guards.append(ref)
                lower = ref.details.get("lower_strength_to")
                if not ref.passed and lower is not None:  # 한 단계 낮춰 그 안만 다시 (10.2절)
                    strengths[i] = lower
                    retry_next.add(i)
        clock.lap("guards", t)

        if not retry_next or clock.over or rounds == MAX_PLAN_ROUNDS:
            break
        # 시간 예산 2순위로 줄이는 일: 다시 뽑기 회차
        need = clock.estimate("plan") + clock.estimate("variant") * len(retry_next)
        if not clock.can_afford(need, "plan_round"):
            break
        if dna is not None:
            blends = _blend(original, dna, selection, strengths)
        retry = retry_next
        retry_axes = failed_axes or None  # 걸린 축만 다시 뽑는다 (사용자가 고른 값은 planner가 유지)

    report("정리 중", 95)
    assert plan is not None
    return PipelineResult(
        variants=results,
        diagnosis=diagnosis,
        plan=plan,
        plan_rounds=rounds,
        timed_out=clock.over,
        timings=clock.timings | {"total": round(time.monotonic() - clock.start, 2)},
        skipped=clock.skipped,
    )
