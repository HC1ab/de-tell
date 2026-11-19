"""프리셋 범위·추천 (#17)과 스타일 축 공통 계산."""

import pytest
from fastapi.testclient import TestClient

from api import deps
from api.main import app
from worker.contracts.selection import Preset
from worker.contracts.style import Density, FontClass, RadiusGrade, ShadowGrade, StyleVector, Temperature
from worker.presets import HueRange, load_presets, recommend, recommend_for_tree
from worker.utils import style_axes as ax
from worker.utils.config import load_yaml
from worker.utils.palette import tree_palette


def test_six_presets_defined_with_valid_axes():
    presets = load_presets()
    assert set(presets) == set(Preset)
    for p in presets.values():
        assert p.temperature and p.font_class and p.radius and p.shadow and p.density
        assert p.industries


def test_radius_and_shadow_have_three_grades():
    # 11절 색 고정 시 규칙의 전제: 모서리·그림자 등급 3단계 이상
    assert len(RadiusGrade) >= 3 and len(ShadowGrade) >= 3
    used_r = {g for p in load_presets().values() for g in p.radius}
    used_s = {g for p in load_presets().values() for g in p.shadow}
    assert used_r == set(RadiusGrade) and used_s == set(ShadowGrade)


def test_hue_range():
    assert HueRange(relative=25).contains(280, original_hue=265)
    assert not HueRange(relative=25).contains(200, original_hue=265)
    assert HueRange(ranges=[(350, 20)]).contains(5)
    assert not HueRange(ranges=[(20, 100)]).contains(250)
    assert HueRange(any=True).contains(123)


def test_violations():
    tech = load_presets()[Preset.TECH_MINIMAL]
    ok = StyleVector(
        accent_hue=250, temperature=Temperature.COOL, font_class=FontClass.SANS,
        radius=RadiusGrade.SOFT, shadow=ShadowGrade.LIGHT, density=Density.NORMAL,
    )  # fmt: skip
    assert tech.violations(ok, original_hue=260) == []
    bad = ok.model_copy(update={"font_class": FontClass.SERIF, "radius": RadiusGrade.ROUND})
    assert tech.violations(bad, original_hue=260) == ["font_class", "radius"]


def test_recommend_by_industry_and_temperature():
    first = recommend("성수동 베이커리 카페", Temperature.WARM)[0]
    assert first.preset.id == Preset.LOCAL_SHOP
    assert any("업종" in r for r in first.reasons)
    assert recommend("AI 자동화 SaaS 플랫폼", Temperature.COOL)[0].preset.id == Preset.TECH_MINIMAL


def test_english_keywords_match_whole_words_only():
    # 'AI'가 'domain' 안에서 걸리던 문제 (example.com end-to-end에서 발견)
    first = recommend("example domain for illustrative examples", Temperature.WARM)[0]
    assert not any("업종" in r for r in first.reasons)
    assert recommend("Build AI agents", Temperature.NEUTRAL)[0].preset.id == Preset.TECH_MINIMAL
    assert (
        recommend("우리 카페에서 만나요", Temperature.NEUTRAL)[0].preset.id == Preset.LOCAL_SHOP
    )  # 한글은 조사 붙어도


def test_recommend_falls_back_to_default_order():
    order = load_yaml("presets.yaml")["recommend"]["default_order"]
    recs = recommend("", Temperature.NEUTRAL)
    neutral_first = [r.preset.id.value for r in recs if r.score == recs[0].score]
    assert neutral_first == [p for p in order if p in neutral_first]


def test_font_class():
    assert ax.font_class('"Gowun Batang", serif') == FontClass.SERIF
    assert ax.font_class("Inter, sans-serif") == FontClass.SANS
    assert ax.font_class('"Some Unknown Font", cursive') == FontClass.HANDWRITING
    assert ax.font_class('"Noto Serif KR"') == FontClass.SERIF
    assert ax.font_class('"알 수 없는 글꼴"') == FontClass.SANS
    assert "Gaegu" in ax.free_font_candidates(FontClass.HANDWRITING)
    assert ax.free_font_candidates(FontClass.HANDWRITING, near_width=0.6)[0] == "Nanum Pen Script"


def test_radius_shadow_density_grades():
    assert ax.radius_grade(0) == RadiusGrade.SHARP
    assert ax.radius_grade(6) == RadiusGrade.SOFT
    assert ax.radius_grade(16) == RadiusGrade.ROUND
    assert ax.radius_px("50%") > 100 and ax.radius_px("8px 8px") == 8
    assert ax.shadow_grade("none") == ShadowGrade.NONE
    assert ax.shadow_grade("rgba(0, 0, 0, 0.1) 0px 1px 3px 0px") == ShadowGrade.LIGHT
    assert ax.shadow_grade("rgba(0, 0, 0, 0.2) 0px 20px 40px 0px") == ShadowGrade.STRONG
    assert ax.shadow_grade("rgba(0, 0, 0, 0) 0px 20px 40px 0px") == ShadowGrade.NONE
    assert ax.density_grade(24) == Density.TIGHT and ax.density_grade(128) == Density.LOOSE


@pytest.mark.parametrize(
    ("colors", "expected"),
    [
        ([("#F4F1EA", 4), ("#D97757", 1)], Temperature.WARM),  # 크림 + 테라코타
        ([("#f8fafc", 4), ("#2563eb", 1)], Temperature.COOL),  # 슬레이트 + 파랑
        ([("#ffffff", 4), ("#111111", 1)], Temperature.NEUTRAL),
    ],
)
def test_palette_temperature(colors, expected):
    assert ax.palette_temperature(colors) == expected


def test_tree_palette_roles(tree_from_html):
    tree = tree_from_html(
        '<body style="margin:0;background:#fbf7f0;color:#2b2118">'
        '<section style="padding:80px"><h1>동네 빵집</h1><p>매일 아침 굽는 빵</p>'
        '<button style="background:#c2410c;color:#fff;border:0;padding:16px 32px">예약하기</button></section>'
        '<section style="background:#efe6d8;padding:80px"><p>오시는 길</p></section></body>'
    )
    pal = tree_palette(tree)
    roles = {e.role: e.hex for e in pal}
    assert roles["background"] == "#fbf7f0"
    assert roles["text"] == "#2b2118"
    assert roles["primary"] == "#c2410c"
    assert abs(sum(e.area for e in pal) - 1) < 0.05
    rec = recommend_for_tree(tree)[0]
    assert rec.preset.id == Preset.LOCAL_SHOP  # '빵' + 따뜻한 팔레트


def test_presets_api_without_project():
    app.dependency_overrides[deps.get_db] = lambda: None
    try:
        res = TestClient(app).get("/api/presets")
    finally:
        app.dependency_overrides.clear()
    assert res.status_code == 200
    body = res.json()
    assert len(body["presets"]) == 6 and body["recommended"] is None
    tech = next(p for p in body["presets"] if p["id"] == "tech_minimal")
    assert tech["ranges"]["accent_hue"]["relative"] == 25
