import pytest

from worker.contracts.dna import DnaSource, PaletteColor, StyleDna
from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.style import Density, FontClass, RadiusGrade, ShadowGrade, StyleVector, Temperature
from worker.guards.reference import check_reference, differing_axes, layout_similarity

MINE = """
<section style="padding:60px"><h1>동네 빵집의 아침 빵</h1><img src="/img/bread.jpg" width="300" height="200"></section>
<section style="padding:40px;display:flex;gap:20px"><div><h3>식빵</h3><p>매일 아침 일곱 시에 구워요</p></div><div><h3>바게트</h3><p>겉은 바삭하고 속은 촉촉해요</p></div></section>
"""
REFERENCE = """
<header style="height:80px"><img src="https://ref.example.com/logo.svg" width="120" height="40"></header>
<section style="padding:200px 80px;text-align:center"><h1>Slow coffee for slow mornings</h1></section>
<section style="padding:80px;display:grid;grid-template-columns:1fr 1fr 1fr"><p>a</p><p>b</p><p>c</p></section>
"""

DNA = StyleDna(
    source=DnaSource.URL,
    palette=[
        PaletteColor(hex="#f6f1e7", role="background", area=0.7),
        PaletteColor(hex="#b4532a", role="primary", area=0.05),
    ],
    font_class=FontClass.SERIF,
    radius=RadiusGrade.ROUND,
    shadow=ShadowGrade.STRONG,
    density=Density.LOOSE,
)


def _vec(**kw) -> StyleVector:
    base = dict(
        accent_hue=45.0,
        temperature=Temperature.WARM,
        font_class=FontClass.SERIF,
        radius=RadiusGrade.ROUND,
        shadow=ShadowGrade.STRONG,
        density=Density.LOOSE,
    )
    return StyleVector(**{**base, **kw})


@pytest.fixture
def pages(tree_from_html):
    mine = tree_from_html(MINE)
    return {
        "original": {"desktop": mine},
        "patched": {"desktop": tree_from_html(MINE + "<style>h1{color:#b4532a}</style>")},
        "reference": tree_from_html(REFERENCE),
    }


def test_passes_when_two_axes_differ(pages):
    vec = _vec(font_class=FontClass.SANS, radius=RadiusGrade.SOFT)
    r = check_reference(
        vec, DNA, pages["patched"], pages["reference"], original=pages["original"], strength=60
    )
    assert r.passed, r.reasons
    assert r.kind == GuardKind.REFERENCE
    assert r.details["different_axes"] == ["font_class", "radius"]
    assert r.details["asset_matches"] == 0 and r.details["assets_added_by_patch"] == 0
    lay = r.details["layout_similarity"]
    assert lay["after"] <= lay["before"] + 0.01


def test_too_close_style_lowers_strength(pages):
    vec = _vec(radius=RadiusGrade.SOFT)  # 다른 축 1개
    r = check_reference(vec, DNA, pages["patched"], pages["reference"], strength=90)
    assert not r.passed
    assert r.details["lower_strength_to"] == 60
    r30 = check_reference(vec, DNA, pages["patched"], pages["reference"], strength=30)
    assert r30.details["hide"] is True and r30.details["lower_strength_to"] is None
    assert any("속성을 줄여" in reason for reason in r30.reasons)


def test_hue_counts_as_different_only_when_far():
    assert "accent_hue" not in differing_axes(_vec(accent_hue=45), DNA, 30)  # 테라코타 색상각과 비슷
    assert "accent_hue" in differing_axes(_vec(accent_hue=250), DNA, 30)


def test_unknown_dna_axes_do_not_count_as_different():
    sparse = StyleDna(
        source=DnaSource.SCREENSHOT, palette=[PaletteColor(hex="#b4532a", role="primary", area=0.1)]
    )
    diff = differing_axes(_vec(font_class=FontClass.SANS, radius=RadiusGrade.SHARP), sparse, 30)
    assert diff == []  # 글꼴·모양을 모르는 DNA는 색 축만 비교하고, 색은 같다


def test_shared_asset_fails(tree_from_html, pages):
    copied = tree_from_html(MINE.replace("/img/bread.jpg", "https://ref.example.com/logo.svg"))
    vec = _vec(font_class=FontClass.SANS, radius=RadiusGrade.SOFT)
    r = check_reference(vec, DNA, {"desktop": copied}, pages["reference"], strength=60)
    assert not r.passed and r.details["asset_matches"] == 1


def test_patch_adding_text_or_image_fails(tree_from_html, pages):
    patch = "<style>h1::after{content:'Slow coffee for slow mornings'} section{background-image:url(https://ref.example.com/bg.png)}</style>"
    patched = {"desktop": tree_from_html(MINE + patch)}
    vec = _vec(font_class=FontClass.SANS, radius=RadiusGrade.SOFT)
    # 스크린샷 참고(참고 트리 없음)여도 원본에 없던 에셋은 잡는다
    r = check_reference(vec, DNA, patched, None, original=pages["original"], strength=60)
    assert not r.passed and r.details["assets_added_by_patch"] >= 2


def test_reuses_preservation_result(pages):
    vec = _vec(font_class=FontClass.SANS, radius=RadiusGrade.SOFT)
    failed = GuardResult(kind=GuardKind.PRESERVATION, passed=False)
    r = check_reference(vec, DNA, pages["patched"], preservation=failed, strength=60)
    assert not r.passed and "보존" in r.reasons[0]


def test_layout_similarity(pages):
    mine = pages["original"]["desktop"]
    assert layout_similarity(mine, mine) == pytest.approx(1.0)
    assert layout_similarity(mine, pages["reference"]) < 0.9
