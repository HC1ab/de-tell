"""3안 생성 파이프라인 (PRD 5·8절, FR-12). 담당: #35

각 단계 함수가 어디서 어떤 입력으로 불리는지 보여 주는 뼈대다. 단계가 구현되면 이 흐름 그대로 이어진다.

    스냅샷 ─ diagnose ─┐
                       ├─ bind_tokens ─ (blend) ─ plan_tokens ─┬─ 안마다: build_patch ─ apply_rules ─ render
    선택(Selection) ───┘                                       │      ─ 보존 검증 ─ 재진단 게이트(≤3회)
                                                               └─ 3안 모아서: 다양성 ─ 클리셰 ─ (참고 가드)
                                                                  실패 축만 plan_tokens(retry_axes)로 다시

전체 3분 제한(FR-12). 넘으면 그때까지의 결과와 남은 신호를 돌려준다 (8절 5단계).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from worker.collector.render import Renderer
from worker.collector.schema import StyleTree
from worker.collector.snapshot import Snapshot
from worker.contracts.diagnosis import Diagnosis
from worker.contracts.dna import StyleDna
from worker.contracts.guards import GuardResult
from worker.contracts.selection import Selection
from worker.contracts.tokens import CssPatch, TokenSet, Variant
from worker.guards.cliche import check_cliche
from worker.guards.diversity import check_diversity, style_vector
from worker.guards.preserve import check_preservation
from worker.guards.reference import check_reference
from worker.guards.regate import regate
from worker.planner.plan import plan_tokens
from worker.reference.blend import blend
from worker.rules.apply import apply_rules
from worker.signals.base import diagnose
from worker.tokens.bind import bind_tokens
from worker.tokens.patch import build_patch

TIME_LIMIT_S = 180
MAX_FIX_ROUNDS = 3


@dataclass
class VariantResult:
    variant: Variant
    patch: CssPatch
    tokens: TokenSet
    guards: list[GuardResult] = field(default_factory=list)
    patched: dict[str, StyleTree] = field(default_factory=dict)  # 패치 적용 후 뷰포트별 트리
    diagnosis_after: Diagnosis | None = None

    @property
    def visible(self) -> bool:
        """보존 검증을 통과하지 못한 안은 화면에 보여 주지 않는다 (4절 원칙 2)."""
        return all(g.passed for g in self.guards if g.kind == "preservation")


def _apply_variant(original: TokenSet, variant: Variant) -> TokenSet:
    tokens = {role: t.model_copy() for role, t in original.tokens.items()}
    for role, value in variant.tokens.items():
        if role in tokens and not tokens[role].locked:
            tokens[role] = tokens[role].model_copy(update={"value": value})
    return TokenSet(tokens=tokens)


def restyle(
    snapshot: Snapshot,
    selection: Selection,
    dna: StyleDna | None = None,
    reference_snapshot: Snapshot | None = None,
) -> list[VariantResult]:
    deadline = time.monotonic() + TIME_LIMIT_S
    desktop = snapshot.captures["desktop"].tree
    mobile = snapshot.captures["mobile"].tree

    diagnosis = diagnose(desktop, mobile, locked=selection.locks.selectors)
    original = bind_tokens(desktop, selection.locks)
    if dna is not None:
        blend(original, dna, selection)  # TODO(#35): 고정 토큰을 plan_tokens에 넘기기 (#41과 맞춤)

    plan = plan_tokens(diagnosis, selection, original, dna)
    results: list[VariantResult] = []
    with Renderer() as renderer:  # 브라우저 하나로 기준선·안·보정 회차를 모두 렌더
        # 보존 검증은 원본 수집이 아니라 같은 방식으로 렌더한 기준선과 비교한다 (렌더 방식 차이 제외)
        baseline = {name: cap.tree for name, cap in renderer.render(snapshot).items()}
        for variant in plan.variants:
            tokens = _apply_variant(original, variant)
            patch = build_patch(desktop, original, variant, selection.locks)
            patch = apply_rules(desktop, diagnosis, patch, selection)

            res = VariantResult(variant=variant, patch=patch, tokens=tokens)
            for _ in range(MAX_FIX_ROUNDS):
                rendered = renderer.render(snapshot, res.patch)
                res.patched = {name: cap.tree for name, cap in rendered.items()}
                preserve = check_preservation(baseline, res.patched)
                gate = regate(res.patched, selection)
                res.guards = [preserve, gate]
                if gate.passed or time.monotonic() > deadline:
                    break
                res.patch = apply_rules(
                    desktop, diagnosis, res.patch, selection, only=set(gate.retry_signals)
                )
            results.append(res)

    # 3안 전체 검사. TODO(#35): 실패 시 retry_axes로 plan_tokens 재호출 (최대 3회, 시간 제한 안에서)
    vectors = [style_vector(r.tokens) for r in results]
    diversity = check_diversity(vectors, selection.color_fixed)
    for r, vec in zip(results, vectors, strict=True):
        r.guards.append(diversity)
        r.guards.append(check_cliche(r.tokens, selection))
        if dna is not None:
            ref_tree = reference_snapshot.captures["desktop"].tree if reference_snapshot else None
            r.guards.append(check_reference(vec, dna, r.patched, ref_tree))
    return results
