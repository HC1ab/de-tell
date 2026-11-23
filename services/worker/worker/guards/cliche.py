"""새 클리셰 검사 (PRD 8절 4단계, 11절, FR-19). 담당: #43

config/cliches.yaml 군집에 해당하면 그 축만 다시 생성(retry_axes). 사용자가 직접 고른 값은 예외.

- 군집 = 조건 여러 개. 조건을 모두 만족하면 '해당' → 실패하고 retry_axes를 돌려준다
- 클리셰 점수: 군집마다 score × (맞은 조건 / 전체 조건). 일부만 맞으면 partial_min_ratio 이상일 때만 센다.
  details.score로 내보내고 11절 목표(10점 이하)는 details.score_ok로 표시한다 (판정에는 쓰지 않음)
- token_checkable: false인 군집은 건너뛴다 (배치·문구·마크업이라 토큰으로 판정할 수 없음)
- 사용자가 고른 값: 잠근 색·메인 색·참고 색(color), 참고 글꼴(font), 참고 모양(shape).
  해당 군집의 맞은 조건이 모두 사용자 값에서 왔으면 예외로 통과시키고, 아니면 사용자 축을 뺀 축만 다시 뽑는다
"""

from __future__ import annotations

from dataclasses import dataclass

from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.selection import RefAttr, Selection
from worker.contracts.tokens import TokenRole, TokenSet
from worker.utils.color import delta_e, to_hex
from worker.utils.config import load_yaml
from worker.utils.css import first_font, shadows
from worker.utils.style_axes import font_class, oklch_raw, radius_px, shadow_grade

COLOR_AXES = frozenset({"accent_hue", "temperature"})
_ACHROMATIC_C = 0.02


@dataclass
class ClusterMatch:
    id: str
    name: str
    matched: int
    total: int
    score: float
    user_only: bool  # 맞은 조건이 모두 사용자가 고른 값에서 나옴
    retry_axes: list[str]

    @property
    def hit(self) -> bool:
        return self.total > 0 and self.matched == self.total


def _get(tokens: TokenSet, role: str) -> str | None:
    t = tokens.tokens.get(TokenRole(role))
    return t.value if t is not None and t.value else None


def _cond_axis(cond: dict) -> str:
    """조건이 어느 스타일 축에 걸린 것인지 (사용자 선택 예외 판단용)."""
    role = cond.get("role") or cond.get("roles", [""])[0]
    if role.startswith("color."):
        return "color"
    if role.startswith("font."):
        return "font_class"
    if role.startswith("radius."):
        return "radius"
    if role.startswith("shadow."):
        return "shadow"
    return ""


def _check(cond: dict, tokens: TokenSet) -> bool:
    kind = cond["type"]
    if kind == "token_present":
        return _get(tokens, cond["role"]) is not None
    if kind in ("radius_max", "radius_min", "radius_equal"):
        vals = [radius_px(v) for r in cond["roles"] if (v := _get(tokens, r)) is not None]
        vals = [v for v in vals if v is not None]
        if not vals:
            return False
        if kind == "radius_max":
            return all(v <= cond["px"] for v in vals)
        if kind == "radius_min":
            return all(v >= cond["px"] for v in vals)
        return len(vals) >= 2 and len(set(vals)) == 1

    value = _get(tokens, cond["role"])
    if value is None:
        return False
    if kind == "color_near":
        return to_hex(value) is not None and delta_e(value, cond["hex"]) <= cond["delta_e_max"]
    if kind == "color_oklch":
        o = oklch_raw(value)
        if o is None:
            return False
        light, chroma, hue, _ = o
        if "l_max" in cond and light > cond["l_max"]:
            return False
        if "l_min" in cond and light < cond["l_min"]:
            return False
        if "c_min" in cond and chroma < cond["c_min"]:
            return False
        if "c_max" in cond and chroma > cond["c_max"]:
            return False
        if "hues" in cond:
            return hue is not None and any(lo <= hue <= hi for lo, hi in cond["hues"])
        return True
    if kind == "font_in":
        return first_font(value).lower() in {f.lower() for f in cond["families"]}
    if kind == "font_class":
        return font_class(value).value in cond["classes"]
    if kind == "shadow_none":
        return shadow_grade(value).value == 0
    if kind == "shadow_gray":
        for s in shadows(value):
            o = oklch_raw(s.color)
            if o is None or s.inset:
                continue
            _, chroma, _, alpha = o
            if (
                chroma < _ACHROMATIC_C
                and cond["alpha_min"] <= alpha <= cond["alpha_max"]
                and s.blur <= cond["blur_max"]
            ):
                return True
        return False
    raise ValueError(f"cliches.yaml: 알 수 없는 조건 종류 {kind}")


def user_axes(selection: Selection) -> set[str]:
    """사용자가 직접 값을 정한 축. 색은 'color'로 묶는다."""
    out: set[str] = set()
    if selection.color_fixed:
        out.add("color")
    if RefAttr.FONT in selection.reference_attrs:
        out.add("font_class")
    if RefAttr.SHAPE in selection.reference_attrs:
        out |= {"radius", "shadow"}
    return out


def _expand(axes: set[str]) -> set[str]:
    return (axes - {"color"}) | (COLOR_AXES if "color" in axes else set())


def evaluate(tokens: TokenSet, selection: Selection | None = None) -> list[ClusterMatch]:
    """군집별 일치 정도. 점수가 0인 군집도 포함한다."""
    cfg = load_yaml("cliches.yaml")
    partial_min = cfg["scoring"]["partial_min_ratio"]
    chosen = user_axes(selection) if selection else set()
    out = []
    for cid, spec in cfg["clusters"].items():
        conds = spec.get("conditions") or []
        if spec.get("token_checkable", True) is False or not conds:
            continue
        results = [(c, _check(c, tokens)) for c in conds]
        matched = [c for c, ok in results if ok]
        ratio = len(matched) / len(conds)
        score = spec["score"] * ratio if ratio >= partial_min else 0.0
        user_only = bool(matched) and all(_cond_axis(c) in chosen for c in matched)
        retry = [a for a in spec.get("retry_axes", []) if a not in _expand(chosen)]
        out.append(
            ClusterMatch(
                id=cid,
                name=spec["name"],
                matched=len(matched),
                total=len(conds),
                score=round(score, 1),
                user_only=user_only,
                retry_axes=retry,
            )
        )
    return out


def check_cliche(tokens: TokenSet, selection: Selection) -> GuardResult:
    cfg = load_yaml("cliches.yaml")["scoring"]
    matches = evaluate(tokens, selection)
    total = round(sum(m.score for m in matches if not m.user_only), 1)
    hits = [m for m in matches if m.hit]
    blocking = [m for m in hits if not m.user_only and m.retry_axes]
    exempt = [m for m in hits if m not in blocking]

    axes: list[str] = []
    for m in blocking:
        axes += [a for a in m.retry_axes if a not in axes]
    reasons = [f"새 클리셰 '{m.name}'에 해당" for m in blocking]
    details = {
        "score": total,
        "score_ok": total <= cfg["max_total"],
        "clusters": [
            {"id": m.id, "matched": m.matched, "total": m.total, "score": m.score}
            for m in matches
            if m.matched
        ],
        "exempt": [{"id": m.id, "reason": "사용자가 직접 고른 값"} for m in exempt],
    }
    return GuardResult(
        kind=GuardKind.CLICHE, passed=not blocking, reasons=reasons, retry_axes=axes, details=details
    )
