"""참고 반영 속성·강도 보간과 3안 구성 (PRD 10.2절, FR-26). 담당: #41

색은 OKLCH에서 원본 역할색 ↔ 참고 역할색 보간, 모서리·그림자는 수치 보간. 잠금이 항상 우선.

- 3안 구성: 속성을 1~2개 고르면 세 안 모두 같은 속성·강도. 세 개를 모두 고르면 ① 색 ② 색 + 모양 ③ 색 + 글꼴 + 모양
- 색: 역할이 같은 색끼리 L·C는 선형, 색상각은 짧은 쪽으로 보간. 참고 DNA에 그 역할이 없으면 바꾸지 않는다.
  보간 뒤 본문 대비가 4.5:1보다 낮으면 글자색 밝기만 고친다
- 모양: DNA는 등급만 있어 등급 대표값(config/style.yaml blend)으로 바꾼 뒤 수치 보간
- 글꼴: 보간이 안 되므로 반영하면 제목 글꼴을 참고 DNA의 무료 글꼴 후보 1순위로 바꾼다 (60% 이상, Selection이 검사)
- 잠금: Token.locked이거나 값이 잠근 색이면 건드리지 않는다
- 원본 유지율·참고 반영률 (FR-26 화면 표시): 토큰마다 '참고 쪽으로 옮긴 비율'을 재서 평균
"""

from __future__ import annotations

from dataclasses import dataclass, field

from worker.contracts.dna import StyleDna
from worker.contracts.selection import RefAttr, Selection
from worker.contracts.tokens import TokenRole, TokenSet
from worker.utils.color import contrast, parse, to_hex
from worker.utils.config import load_yaml
from worker.utils.css import first_font, font_families, shadows
from worker.utils.style_axes import oklch_raw, radius_px

_COLOR_ROLES = {
    "background": TokenRole.BACKGROUND,
    "surface": TokenRole.SURFACE,
    "text": TokenRole.TEXT,
    "primary": TokenRole.PRIMARY,
    "accent": TokenRole.ACCENT,
}


@dataclass
class BlendVariant:
    attrs: list[RefAttr]  # 이 안에 반영한 속성 (쌓기 수 = len)
    tokens: dict[TokenRole, str] = field(default_factory=dict)  # planner가 바꾸지 않을 고정 값
    applied: dict[TokenRole, float] = field(default_factory=dict)  # 토큰별 참고 쪽으로 옮긴 비율 0~1
    retention: float = 1.0  # 원본 유지율
    reflection: float = 0.0  # 참고 반영률

    @property
    def stack(self) -> int:
        return len(self.attrs)


def variant_attrs(selection: Selection) -> list[list[RefAttr]]:
    """안 3개에 반영할 속성 (10.2절 '3안 구성')."""
    attrs = [a for a in (RefAttr.COLOR, RefAttr.SHAPE, RefAttr.FONT) if a in selection.reference_attrs]
    if len(attrs) == 3:
        return [[RefAttr.COLOR], [RefAttr.COLOR, RefAttr.SHAPE], [RefAttr.COLOR, RefAttr.SHAPE, RefAttr.FONT]]
    return [attrs, attrs, attrs]


# ───────────── 색 ─────────────


def lerp_color(a: str, b: str, t: float) -> str:
    """OKLCH 보간. 한쪽이 무채색이면 다른 쪽 색상각을 쓴다."""
    oa, ob = oklch_raw(a), oklch_raw(b)
    if oa is None or ob is None:
        return a
    la, ca, ha, _ = oa
    lb, cb, hb, _ = ob
    if ha is None or ca < 0.01:
        ha = hb
    if hb is None or cb < 0.01:
        hb = ha
    h = None
    if ha is not None and hb is not None:
        d = ((hb - ha + 180) % 360) - 180
        h = (ha + t * d) % 360
    lch = f"oklch({la + t * (lb - la):.4f} {ca + t * (cb - ca):.4f} {h if h is not None else 0:.2f})"
    return to_hex(lch) or a


def _fix_contrast(text: str, bg: str, minimum: float) -> str:
    """글자색 밝기만 배경 반대쪽으로 옮겨 대비를 맞춘다."""
    if contrast(text, bg) >= minimum:
        return text
    o, ob = oklch_raw(text), oklch_raw(bg)
    if o is None or ob is None:
        return text
    lt, c, h, _ = o
    target = 0.0 if ob[0] > 0.5 else 1.0
    for i in range(1, 21):
        cand = to_hex(f"oklch({lt + (target - lt) * i / 20:.4f} {c:.4f} {h or 0:.2f})")
        if cand and contrast(cand, bg) >= minimum:
            return cand
    return "#000000" if target == 0 else "#ffffff"


# ───────────── 모양 ─────────────


def _shadow_value(y: float, blur: float, alpha: float, color: str = "rgb(0, 0, 0)") -> str:
    if alpha <= 0.001 or (blur <= 0 and y <= 0):
        return "none"
    c = parse(color)
    r, g, b = (round(v * 255) for v in c.convert("srgb").coords()) if c else (0, 0, 0)
    return f"0 {y:.0f}px {blur:.0f}px rgba({r}, {g}, {b}, {alpha:.2f})"


def lerp_shadow(original: str, grade: int, t: float) -> str:
    target = load_yaml("style.yaml")["blend"]["shadow"][grade]
    s = next((sh for sh in shadows(original or "none") if not sh.inset), None)
    o = oklch_raw(s.color) if s else None
    y0, b0, a0 = (s.y, s.blur, o[3] if o else 0.0) if s else (0.0, 0.0, 0.0)
    return _shadow_value(
        y0 + t * (target["y"] - y0),
        b0 + t * (target["blur"] - b0),
        a0 + t * (target["alpha"] - a0),
        s.color if s else "rgb(0, 0, 0)",
    )


# ───────────── 3안 ─────────────


def blend_variants(original: TokenSet, dna: StyleDna, selection: Selection) -> list[BlendVariant]:
    cfg = load_yaml("style.yaml")["blend"]
    t = (selection.reference_strength or 0) / 100
    locked_colors = {c.lower() for c in selection.locks.colors}

    def editable(role: TokenRole) -> bool:
        tok = original.tokens.get(role)
        if tok is None or tok.locked:
            return False
        return not (role.value.startswith("color.") and (to_hex(tok.value) or "").lower() in locked_colors)

    ref_colors = {_COLOR_ROLES[c.role]: c.hex for c in dna.palette if c.role in _COLOR_ROLES}
    out = []
    for attrs in variant_attrs(selection):
        v = BlendVariant(attrs=attrs)
        if RefAttr.COLOR in attrs:
            for role, ref in ref_colors.items():
                if editable(role):
                    v.tokens[role] = lerp_color(original.tokens[role].value, ref, t)
                    v.applied[role] = t
                elif role in original.tokens:
                    v.applied[role] = 0.0
            # 배경만 바뀌어도 본문 대비가 깨질 수 있어 글자색을 함께 본다 (잠근 글자색은 그대로)
            bg = v.tokens.get(TokenRole.BACKGROUND) or _val(original, TokenRole.BACKGROUND)
            text = v.tokens.get(TokenRole.TEXT) or _val(original, TokenRole.TEXT)
            if bg and text and editable(TokenRole.TEXT):
                fixed = _fix_contrast(text, bg, cfg["body_contrast_min"])
                if fixed != text or TokenRole.TEXT in v.tokens:
                    v.tokens[TokenRole.TEXT] = fixed
        if RefAttr.SHAPE in attrs:
            if dna.radius is not None:
                target = cfg["radius_px"][int(dna.radius)]
                for role in (TokenRole.RADIUS_CARD, TokenRole.RADIUS_BUTTON):
                    if editable(role):
                        r0 = radius_px(original.tokens[role].value) or 0.0
                        r0 = min(r0, cfg["radius_px"][-1] * 4)  # 999px 같은 알약 모양은 상한을 둔다
                        v.tokens[role] = f"{round(r0 + t * (target - r0))}px"
                        v.applied[role] = t
                    elif role in original.tokens:
                        v.applied[role] = 0.0
            if dna.shadow is not None:
                role = TokenRole.SHADOW_CARD
                if editable(role):
                    v.tokens[role] = lerp_shadow(original.tokens[role].value, int(dna.shadow), t)
                    v.applied[role] = t
                elif role in original.tokens:
                    v.applied[role] = 0.0
        if RefAttr.FONT in attrs and dna.font_candidates:
            role = TokenRole.FONT_HEADING
            if editable(role):
                old = original.tokens[role].value
                generic = next(
                    (f for f in reversed(font_families(old)) if f in _GENERIC_FAMILIES), "sans-serif"
                )
                if first_font(old).lower() != dna.font_candidates[0].lower():
                    v.tokens[role] = f'"{dna.font_candidates[0]}", {generic}'
                v.applied[role] = 1.0  # 글꼴은 바꾸거나 안 바꾸거나
            elif role in original.tokens:
                v.applied[role] = 0.0
        _rates(v, original)
        out.append(v)
    return out


_GENERIC_FAMILIES = {"serif", "sans-serif", "cursive", "fantasy", "monospace", "system-ui"}


def _val(tokens: TokenSet, role: TokenRole) -> str | None:
    tok = tokens.tokens.get(role)
    return tok.value if tok else None


def _rates(v: BlendVariant, original: TokenSet) -> None:
    """원본 유지율 = 모든 토큰의 (1 - 옮긴 비율) 평균. 참고 반영률 = 고른 속성에 걸린 토큰의 옮긴 비율 평균."""
    n = len(original.tokens) or 1
    v.retention = round(sum(1 - v.applied.get(r, 0.0) for r in original.tokens) / n, 3)
    v.reflection = round(sum(v.applied.values()) / len(v.applied), 3) if v.applied else 0.0


def blend(original: TokenSet, dna: StyleDna, selection: Selection) -> list[dict]:
    """3안 각각에 고정할 토큰 값 (안 순서대로). planner가 이 값은 바꾸지 않고 나머지 축만 벌린다."""
    return [v.tokens for v in blend_variants(original, dna, selection)]
