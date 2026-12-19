import pytest

from worker.contracts.style import Density, FontClass, RadiusGrade, ShadowGrade, StyleVector, Temperature
from worker.contracts.tokens import Token, TokenRole, TokenSet
from worker.guards.diversity import check_diversity, distance, style_vector


def _vec(
    hue=250.0, temp=Temperature.COOL, font=FontClass.SANS, radius=RadiusGrade.SOFT, shadow=ShadowGrade.LIGHT
):
    return StyleVector(
        accent_hue=hue,
        temperature=temp,
        font_class=font,
        radius=radius,
        shadow=shadow,
        density=Density.NORMAL,
    )


def _tokens(**values: str) -> TokenSet:
    types = {"color": "color", "font": "fontFamily", "radius": "dimension", "shadow": "shadow"}
    tokens = {}
    for key, value in values.items():
        role = TokenRole(key.replace("__", ".").replace("_", "-"))
        tokens[role] = Token(role=role, type=types[role.value.split(".")[0]], value=value)
    return TokenSet(tokens=tokens)


def test_style_vector_from_tokens():
    v = style_vector(
        _tokens(
            color__background="#F4F1EA",
            color__primary="#8a5a44",
            color__accent="#D97757",
            font__heading='"Gowun Batang", serif',
            radius__card="0px",
            shadow__card="none",
        )
    )
    assert 30 < v.accent_hue < 60
    assert v.temperature == Temperature.WARM
    assert v.font_class == FontClass.SERIF
    assert v.radius == RadiusGrade.SHARP and v.shadow == ShadowGrade.NONE


def test_style_vector_falls_back_to_primary_and_button_radius():
    v = style_vector(
        _tokens(color__primary="#2563eb", radius__button="12px", shadow__card="0 8px 24px rgba(0,0,0,.2)")
    )
    assert 255 < v.accent_hue < 270
    assert v.radius == RadiusGrade.ROUND and v.shadow == ShadowGrade.STRONG
    assert v.font_class == FontClass.SANS  # 글꼴 토큰 없음


def test_distance():
    a = _vec()
    assert distance(a, a) == 0
    assert distance(a, _vec(hue=70)) == pytest.approx(1.0)  # 180° 차
    assert distance(a, _vec(font=FontClass.SERIF, radius=RadiusGrade.ROUND)) == 2
    assert distance(_vec(hue=350), _vec(hue=10)) == pytest.approx(20 / 180)  # 360 감싸기


def test_basic_rule_passes_when_spread():
    vs = [
        _vec(250),
        _vec(30, Temperature.WARM, FontClass.SERIF),
        _vec(140, Temperature.NEUTRAL, radius=RadiusGrade.ROUND),
    ]
    r = check_diversity(vs, color_fixed=False, accent_colors=["#2563eb", "#c2410c", "#15803d"])
    assert r.passed, r.reasons
    assert r.details["rule"] == "basic" and len(r.details["pairs"]) == 3


def test_basic_rule_fails_on_close_pair_and_names_retry():
    vs = [_vec(250), _vec(30, Temperature.WARM, FontClass.SERIF), _vec(255)]
    r = check_diversity(vs, color_fixed=False)
    assert not r.passed
    assert r.details["retry_variant"] == 2  # 1안과 겹치는 3안을 다시 뽑는다
    assert {"accent_hue", "font_class", "radius", "shadow"} <= set(r.retry_axes)
    assert "1안과 3안" in r.reasons[0]


def test_basic_rule_checks_accent_delta_e():
    vs = [
        _vec(250),
        _vec(250, Temperature.WARM, FontClass.SERIF, RadiusGrade.ROUND),
        _vec(30, font=FontClass.DISPLAY),
    ]
    r = check_diversity(vs, color_fixed=False, accent_colors=["#2563eb", "#3b82f6", "#c2410c"])
    assert not r.passed
    assert r.retry_axes == ["accent_hue"]
    assert any("강조색 차이" in reason for reason in r.reasons)


def test_color_fixed_rule():
    ok = [
        _vec(font=FontClass.SERIF, radius=RadiusGrade.SHARP, shadow=ShadowGrade.NONE),
        _vec(font=FontClass.SANS, radius=RadiusGrade.SOFT, shadow=ShadowGrade.LIGHT),
        _vec(font=FontClass.DISPLAY, radius=RadiusGrade.ROUND, shadow=ShadowGrade.STRONG),
    ]
    assert check_diversity(ok, color_fixed=True).passed

    bad = [ok[0], ok[1], ok[1].model_copy(update={"font_class": FontClass.DISPLAY})]
    r = check_diversity(bad, color_fixed=True)
    assert not r.passed
    assert r.details["retry_variant"] == 2
    assert set(r.retry_axes) == {"radius", "shadow"}


def test_color_fixed_with_one_free_axis_needs_all_pairs_differ():
    vs = [_vec(font=FontClass.SERIF), _vec(font=FontClass.SANS), _vec(font=FontClass.SANS)]
    r = check_diversity(vs, color_fixed=True, fixed_axes={"radius", "shadow"})
    assert not r.passed and r.retry_axes == ["font_class"]
    vs[2] = _vec(font=FontClass.DISPLAY)
    assert check_diversity(vs, color_fixed=True, fixed_axes={"radius", "shadow"}).passed


def test_color_fixed_counts_reference_stack():
    # 세 속성을 모두 고른 경우 (① 색 ② 색+모양 ③ 색+글꼴+모양): 쌓기 수도 축 하나
    vs = [
        _vec(font=FontClass.SANS, radius=RadiusGrade.SOFT),
        _vec(font=FontClass.SANS, radius=RadiusGrade.ROUND),
        _vec(font=FontClass.SERIF, radius=RadiusGrade.ROUND),
    ]
    assert not check_diversity(vs, color_fixed=True).passed
    assert check_diversity(vs, color_fixed=True, stack_counts=[1, 2, 3]).passed


def test_identical_vectors_pass_on_stack_but_are_reported():
    """세 속성을 모두 고르면 쌓기 수만으로 통과한다. 스타일 벡터가 똑같은 쌍은 지표용으로 남긴다 (#117)."""
    vs = [_vec(font=FontClass.SANS), _vec(font=FontClass.SANS), _vec(font=FontClass.SERIF)]
    r = check_diversity(
        vs, color_fixed=True, stack_counts=[1, 2, 3], fixed_axes={"font_class", "radius", "shadow"}
    )
    assert r.passed and r.details["identical_pairs"] == [[0, 1]]
    spread = [_vec(font=FontClass.SANS), _vec(font=FontClass.SERIF), _vec(font=FontClass.DISPLAY)]
    assert check_diversity(spread, color_fixed=True, stack_counts=[1, 2, 3]).details["identical_pairs"] == []


def test_all_axes_fixed_cannot_spread():
    r = check_diversity([_vec(), _vec()], color_fixed=True, fixed_axes={"font_class", "radius", "shadow"})
    assert not r.passed and "벌릴 수 없음" in r.reasons[0]


def test_single_variant_passes():
    assert check_diversity([_vec()], color_fixed=False).passed
