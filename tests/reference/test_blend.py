import pytest

from worker.contracts.dna import DnaSource, PaletteColor, StyleDna
from worker.contracts.selection import Locks, RefAttr, Selection
from worker.contracts.style import FontClass, RadiusGrade, ShadowGrade
from worker.contracts.tokens import Token, TokenRole, TokenSet
from worker.reference.blend import blend, blend_variants, lerp_color, variant_attrs
from worker.utils.color import contrast, delta_e
from worker.utils.css import first_font, shadows

_TYPES = {"color": "color", "font": "fontFamily", "radius": "dimension", "shadow": "shadow"}


def _tokens(values: dict[str, str], locked: set[str] = frozenset()) -> TokenSet:
    return TokenSet(
        tokens={
            TokenRole(k): Token(role=TokenRole(k), type=_TYPES[k.split(".")[0]], value=v, locked=k in locked)
            for k, v in values.items()
        }
    )


ORIGINAL = {
    "color.background": "#ffffff",
    "color.text": "#111827",
    "color.primary": "#6366f1",
    "color.accent": "#8b5cf6",
    "font.heading": "Inter, sans-serif",
    "font.body": "Inter, sans-serif",
    "radius.card": "8px",
    "radius.button": "8px",
    "shadow.card": "0 1px 3px rgba(0, 0, 0, 0.1)",
}
DNA = StyleDna(
    source=DnaSource.URL,
    palette=[
        PaletteColor(hex="#f6f1e7", role="background", area=0.7),
        PaletteColor(hex="#2a2420", role="text", area=0.1),
        PaletteColor(hex="#b4532a", role="primary", area=0.05),
    ],
    font_class=FontClass.SERIF,
    font_candidates=["Gowun Batang", "Hahmlet"],
    radius=RadiusGrade.ROUND,
    shadow=ShadowGrade.NONE,
)


def _sel(attrs, strength, **kw) -> Selection:
    return Selection(reference_attrs=attrs, reference_strength=strength, **kw)


def test_variant_composition():
    assert variant_attrs(_sel([RefAttr.COLOR], 30)) == [[RefAttr.COLOR]] * 3
    two = variant_attrs(_sel([RefAttr.SHAPE, RefAttr.COLOR], 60))
    assert two == [[RefAttr.COLOR, RefAttr.SHAPE]] * 3
    three = variant_attrs(_sel([RefAttr.FONT, RefAttr.COLOR, RefAttr.SHAPE], 60))
    assert [len(a) for a in three] == [1, 2, 3]
    assert three[0] == [RefAttr.COLOR] and RefAttr.FONT in three[2]


def test_lerp_color_endpoints_and_midpoint():
    assert lerp_color("#6366f1", "#b4532a", 0) == "#6366f1"
    assert delta_e(lerp_color("#6366f1", "#b4532a", 1), "#b4532a") < 1
    mid = lerp_color("#6366f1", "#b4532a", 0.5)
    assert delta_e(mid, "#6366f1") > 10 and delta_e(mid, "#b4532a") > 10
    # 무채색 ↔ 유채색은 유채색 색상각을 쓴다 (회색을 거쳐 엉뚱한 색이 되지 않음)
    assert lerp_color("#ffffff", "#f6f1e7", 0.5) not in ("#ffffff", "#f6f1e7")


@pytest.mark.parametrize("strength", [30, 60, 90])
def test_color_strength_moves_toward_reference(strength):
    v = blend_variants(_tokens(ORIGINAL), DNA, _sel([RefAttr.COLOR], strength))[0]
    d_orig = delta_e(v.tokens[TokenRole.PRIMARY], ORIGINAL["color.primary"])
    d_ref = delta_e(v.tokens[TokenRole.PRIMARY], "#b4532a")
    if strength == 30:
        assert d_orig < d_ref
    if strength == 90:
        assert d_ref < d_orig
    assert TokenRole.ACCENT not in v.tokens  # 참고에 강조색 역할이 없으면 그대로
    assert v.reflection == pytest.approx(strength / 100)


def test_body_contrast_kept_when_only_background_changes():
    # 참고 배경이 어둡고 글자 역할은 없음 → 원래 어두운 글자색을 밝게 고친다
    dark_bg = DNA.model_copy(update={"palette": [PaletteColor(hex="#1c1917", role="background", area=0.8)]})
    v = blend_variants(_tokens(ORIGINAL), dark_bg, _sel([RefAttr.COLOR], 90))[0]
    assert contrast(v.tokens[TokenRole.TEXT], v.tokens[TokenRole.BACKGROUND]) >= 4.5


def test_shape_interpolation():
    v = blend_variants(_tokens(ORIGINAL), DNA, _sel([RefAttr.SHAPE], 60))[0]
    assert v.tokens[TokenRole.RADIUS_CARD] == "13px"  # 8 + 0.6 × (16 − 8)
    s = shadows(v.tokens[TokenRole.SHADOW_CARD])
    assert s and s[0].blur < 3  # 그림자 없음 쪽으로 60%
    assert TokenRole.PRIMARY not in v.tokens


def test_font_replaced_with_free_candidate():
    v = blend_variants(_tokens(ORIGINAL), DNA, _sel([RefAttr.FONT, RefAttr.COLOR], 60))[0]
    assert first_font(v.tokens[TokenRole.FONT_HEADING]) == "Gowun Batang"
    assert v.tokens[TokenRole.FONT_HEADING].endswith("sans-serif")
    assert TokenRole.FONT_BODY not in v.tokens


def test_three_attrs_stack():
    vs = blend_variants(_tokens(ORIGINAL), DNA, _sel([RefAttr.COLOR, RefAttr.SHAPE, RefAttr.FONT], 60))
    assert [v.stack for v in vs] == [1, 2, 3]
    assert TokenRole.RADIUS_CARD not in vs[0].tokens and TokenRole.RADIUS_CARD in vs[1].tokens
    assert TokenRole.FONT_HEADING in vs[2].tokens
    assert vs[0].retention > vs[1].retention > vs[2].retention
    # 3안 모두 색은 같은 강도로 같은 값
    assert vs[0].tokens[TokenRole.PRIMARY] == vs[2].tokens[TokenRole.PRIMARY]


def test_locks_win():
    tokens = _tokens(ORIGINAL, locked={"radius.card"})
    sel = _sel([RefAttr.COLOR, RefAttr.SHAPE], 90, locks=Locks(colors=["#6366F1"]))
    v = blend_variants(tokens, DNA, sel)[0]
    assert TokenRole.PRIMARY not in v.tokens  # 잠근 색
    assert TokenRole.RADIUS_CARD not in v.tokens  # 잠근 토큰
    assert v.applied[TokenRole.PRIMARY] == 0 and v.reflection < 0.9


def test_blend_returns_token_dicts_for_pipeline():
    out = blend(_tokens(ORIGINAL), DNA, _sel([RefAttr.COLOR], 30))
    assert len(out) == 3 and all(isinstance(d, dict) for d in out)
    assert all(isinstance(k, TokenRole) for k in out[0])
