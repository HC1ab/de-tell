"""스타일 벡터와 3안 다양성 (PRD 11절, 14.7절, FR-13). 담당: #42

- style_vector: TokenSet → 6축. 축 등급 기준은 config/style.yaml (worker.utils.style_axes)
- distance: 색상각 차/180 + 등급 불일치 1의 가중 합 (가중치는 style.yaml distance.weights)
- check_diversity: 기본 규칙 또는 색 고정 시 규칙 (기준값은 config/guards.yaml diversity). 미달이면 다시 뽑을 안과 축

여백 밀도는 토큰이 없어서 TokenSet에서는 늘 '보통'이다. 3안 사이 비교에는 영향이 없다.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Sequence
from itertools import combinations

from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.style import Density, StyleVector
from worker.contracts.tokens import TokenRole, TokenSet
from worker.utils.color import delta_e
from worker.utils.config import load_yaml
from worker.utils.style_axes import (
    font_class,
    hue_distance,
    oklch_raw,
    palette_temperature,
    radius_grade,
    radius_px,
    shadow_grade,
)

GRADE_AXES = ("temperature", "font_class", "radius", "shadow", "density")
AXES = ("accent_hue", *GRADE_AXES)
STACK_AXIS = "reference_stack"  # 참고 속성 쌓기 수 (10.2절 '3안 구성', 색 고정 시 축 하나로 셈)


def _value(tokens: TokenSet, *roles: TokenRole) -> str | None:
    for r in roles:
        t = tokens.tokens.get(r)
        if t is not None and t.value:
            return t.value
    return None


def style_vector(tokens: TokenSet) -> StyleVector:
    weights = load_yaml("style.yaml")["temperature"]["token_weights"]
    accent = _value(tokens, TokenRole.ACCENT, TokenRole.PRIMARY)
    o = oklch_raw(accent) if accent else None
    colors = [
        (t.value, weights.get(role.value, 0))
        for role, t in tokens.tokens.items()
        if role.value.startswith("color.")
    ]
    return StyleVector(
        accent_hue=(o[2] if o and o[2] is not None else 0.0),
        temperature=palette_temperature(colors),
        font_class=font_class(_value(tokens, TokenRole.FONT_HEADING, TokenRole.FONT_BODY) or ""),
        radius=radius_grade(radius_px(_value(tokens, TokenRole.RADIUS_CARD, TokenRole.RADIUS_BUTTON) or "0")),
        shadow=shadow_grade(_value(tokens, TokenRole.SHADOW_CARD) or "none"),
        density=Density.NORMAL,
    )


def axis_diff(a: StyleVector, b: StyleVector) -> dict[str, float]:
    """축별 차이. 색상각은 0~1 (각도 차/180), 나머지는 같으면 0, 다르면 1."""
    out = {"accent_hue": hue_distance(a.accent_hue, b.accent_hue) / 180}
    for axis in GRADE_AXES:
        out[axis] = 0.0 if getattr(a, axis) == getattr(b, axis) else 1.0
    return out


def distance(a: StyleVector, b: StyleVector) -> float:
    """색상각 차/180 + 등급 불일치 1의 가중 합. 기준값 0.5는 파일럿으로 확정 (15절)."""
    w = load_yaml("style.yaml")["distance"]["weights"]
    return sum(w.get(axis, 1.0) * d for axis, d in axis_diff(a, b).items())


def _pick_retry(failing: list[tuple[int, int]]) -> int:
    """다시 뽑을 안: 실패 쌍에 가장 많이 나온 안. 같으면 뒤쪽 안 (1안 '보수적'을 되도록 유지)."""
    count = Counter(i for pair in failing for i in pair)
    return max(count, key=lambda i: (count[i], i))


def check_diversity(
    vectors: Sequence[StyleVector],
    color_fixed: bool,
    *,
    accent_colors: Sequence[str] | None = None,
    fixed_axes: Collection[str] = (),
    stack_counts: Sequence[int] | None = None,
) -> GuardResult:
    """기본 규칙 또는 색 고정 시 규칙. 미달이면 retry_axes에 다시 뽑을 축, details.retry_variant에 다시 뽑을 안.

    accent_colors: 안별 강조색 (#rrggbb). 기본 규칙의 CIEDE2000 검사에 쓴다. 없으면 그 검사는 건너뛴다
    fixed_axes: 사용자가 정해서 바꿀 수 없는 축 (예: 참고 글꼴을 고르면 font_class). 다시 뽑을 축에서 뺀다
    stack_counts: 안별 참고 속성 쌓기 수 (세 속성을 모두 고른 경우). 색 고정 시 축 하나로 센다.
        세 속성을 모두 고르면 남는 축이 이것 하나라 쌓기 수가 다르면 늘 통과한다. 참고 속성을 쌓아서 3안을 벌리는 것이
        PRD 10.2절의 설계이고, 참고 값이 원본과 같은 축은 벌릴 방법이 없어서 이대로 두기로 했다 (#117).
        대신 스타일 벡터가 똑같은 쌍은 details.identical_pairs로 남긴다
    """
    cfg = load_yaml("guards.yaml")["diversity"]
    if len(vectors) < 2:
        return GuardResult(kind=GuardKind.DIVERSITY, passed=True)
    if color_fixed:
        return _color_fixed_rule(vectors, cfg, fixed_axes, stack_counts)
    return _basic_rule(vectors, cfg, accent_colors, fixed_axes)


def _basic_rule(vectors, cfg, accent_colors, fixed_axes) -> GuardResult:
    pairs, failing, reasons = [], [], []
    retry_axes_by_pair: dict[tuple[int, int], set[str]] = {}
    for i, j in combinations(range(len(vectors)), 2):
        d = distance(vectors[i], vectors[j])
        de = delta_e(accent_colors[i], accent_colors[j]) if accent_colors else None
        pairs.append(
            {"pair": [i, j], "distance": round(d, 3), "accent_delta_e": None if de is None else round(de, 1)}
        )
        axes: set[str] = set()
        if d < cfg["distance_min"]:
            diff = axis_diff(vectors[i], vectors[j])
            axes |= {a for a, v in diff.items() if v == 0 or (a == "accent_hue" and v < 0.1)}
            reasons.append(f"{i + 1}안과 {j + 1}안의 스타일 거리 {d:.2f} < {cfg['distance_min']}")
        if de is not None and de < cfg["accent_delta_e_min"]:
            axes.add("accent_hue")
            reasons.append(f"{i + 1}안과 {j + 1}안의 강조색 차이 {de:.1f} < {cfg['accent_delta_e_min']}")
        if axes:
            failing.append((i, j))
            retry_axes_by_pair[(i, j)] = axes
    return _result(failing, retry_axes_by_pair, reasons, fixed_axes, {"rule": "basic", "pairs": pairs})


def _color_fixed_rule(vectors, cfg, fixed_axes, stack_counts) -> GuardResult:
    free = [a for a in cfg["color_fixed_axes"] if a not in set(fixed_axes)]
    values = [{a: getattr(v, a) for a in free} for v in vectors]
    if stack_counts is not None:
        free.append(STACK_AXIS)
        for vals, n in zip(values, stack_counts, strict=True):
            vals[STACK_AXIS] = n
    details: dict = {"rule": "color_fixed", "free_axes": free, "pairs": []}
    # 쌓기 수만 달라서 통과한 쌍 중 스타일 벡터가 똑같은 것. 통과 여부는 바꾸지 않고 지표(#48)에서 따로 센다 (#117)
    details["identical_pairs"] = [
        [i, j] for i, j in combinations(range(len(vectors)), 2) if vectors[i] == vectors[j]
    ]
    if not free:
        return GuardResult(
            kind=GuardKind.DIVERSITY,
            passed=False,
            reasons=["색이 고정됐고 바꿀 수 있는 축(글꼴·모서리·그림자)도 모두 고정돼 3안을 벌릴 수 없음"],
            details=details,
        )
    need = min(
        cfg["color_fixed_min_diff_axes"], len(free)
    )  # 축이 2개 미만이면 남은 축이 모든 쌍에서 달라야 한다
    failing, reasons = [], []
    retry_axes_by_pair: dict[tuple[int, int], set[str]] = {}
    for i, j in combinations(range(len(vectors)), 2):
        same = {a for a in free if values[i][a] == values[j][a]}
        n_diff = len(free) - len(same)
        details["pairs"].append({"pair": [i, j], "diff_axes": n_diff})
        if n_diff < need:
            failing.append((i, j))
            retry_axes_by_pair[(i, j)] = same
            reasons.append(f"색 고정: {i + 1}안과 {j + 1}안이 {n_diff}개 축만 다름 (필요 {need}개)")
    return _result(failing, retry_axes_by_pair, reasons, fixed_axes, details)


def _result(failing, retry_axes_by_pair, reasons, fixed_axes, details) -> GuardResult:
    if not failing:
        return GuardResult(kind=GuardKind.DIVERSITY, passed=True, details=details)
    target = _pick_retry(failing)
    axes = set().union(*(a for pair, a in retry_axes_by_pair.items() if target in pair))
    axes -= set(fixed_axes) | {STACK_AXIS}  # 쌓기 수는 다시 뽑는 축이 아니라 구성 규칙으로 정해진다
    details["retry_variant"] = target
    return GuardResult(
        kind=GuardKind.DIVERSITY,
        passed=False,
        reasons=reasons,
        retry_axes=sorted(axes, key=AXES.index) if axes else [],
        details=details,
    )
