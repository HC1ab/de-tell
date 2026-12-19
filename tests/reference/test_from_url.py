import pytest
from pydantic import ValidationError

from worker.contracts.dna import DnaSource, StyleDna
from worker.contracts.style import Density, FontClass, RadiusGrade, ShadowGrade
from worker.reference.from_url import extract_from_tree
from worker.utils.style_axes import font_key, pool_family

REF = """
<body style="margin:0;background:#f6f1e7;color:#2a2420;font-family:'Gowun Dodum',sans-serif">
  <section style="padding:120px 64px">
    <h1 style="font-family:'Playfair Display',Georgia,serif">Slow coffee</h1>
    <p>A small roastery.</p>
    <a href="#" style="background:#b4532a;color:#fff;padding:14px 28px;border-radius:999px">Visit</a>
  </section>
  <section style="padding:120px 64px;display:flex;gap:24px">
    <div style="background:#fffaf2;border-radius:20px;box-shadow:0 12px 32px rgba(60,40,20,.18);padding:32px;width:300px"><h3>Beans</h3><p>Ethiopia</p></div>
    <div style="background:#fffaf2;border-radius:20px;box-shadow:0 12px 32px rgba(60,40,20,.18);padding:32px;width:300px"><h3>Drip</h3><p>Every day</p></div>
    <div style="background:#fffaf2;border-radius:20px;box-shadow:0 12px 32px rgba(60,40,20,.18);padding:32px;width:300px"><h3>Class</h3><p>Weekends</p></div>
  </section>
  <img src="logo.png" alt="logo" width="80" height="40">
</body>
"""


@pytest.fixture
def dna(tree_from_html) -> StyleDna:
    return extract_from_tree(tree_from_html(REF))


def test_palette_roles_and_area(dna):
    roles = {c.role: c.hex for c in dna.palette}
    assert roles["background"] == "#f6f1e7"
    assert roles["primary"] == "#b4532a"
    assert "text" in roles
    assert 3 <= len(dna.palette) <= 6
    assert all(0 <= c.area <= 1 for c in dna.palette)
    assert dna.palette == sorted(dna.palette, key=lambda c: -c.area)


def test_font_class_and_free_candidates(dna):
    assert dna.font_class == FontClass.SERIF
    assert dna.font_candidates and "Playfair Display" not in dna.font_candidates
    assert set(dna.font_candidates) <= {
        "Gowun Batang",
        "Nanum Myeongjo",
        "Hahmlet",
        "Song Myung",
        "Noto Serif KR",
    }


def test_own_free_font_comes_first(tree_from_html):
    """참고 페이지가 무료 풀 글꼴을 쓰면(Framer식 굵기 접미사가 붙어도) 그 글꼴이 1순위."""
    html = "<section><h1 style=\"font-family:'IBM Plex Sans KR Regular','IBM Plex Sans KR Regular Placeholder',sans-serif\">브랜드</h1></section>"
    dna = extract_from_tree(tree_from_html(html))
    assert dna.font_candidates[0] == "IBM Plex Sans KR"
    assert len(dna.font_candidates) == len(set(dna.font_candidates)) == 3


@pytest.mark.parametrize(("width", "first"), [(0.962, "Gothic A1"), (0.895, "IBM Plex Sans KR")])
def test_candidates_follow_measured_hangul_width(tree_from_html, width, first):
    """유료·자체 글꼴이면 한 줄짜리 인라인 한글 상자로 잰 폭이 가까운 무료 글꼴부터 (fonts.yaml width)."""
    span = "<span style=\"font-family:'Foo Sans KR';font-size:20px\">가나다라</span>"
    html = f"<section><h1 style=\"font-family:'Foo Sans KR',sans-serif\">제목</h1><p>{span} {span} {span}</p><p>Hello world</p></section>"
    tree = tree_from_html(html)
    for n in tree.nodes:  # 실제 렌더 폭은 CI 글꼴에 따라 달라서 상자 폭만 정해 둔다
        if n.tag == "span":
            n.bbox = n.bbox.model_copy(update={"w": width * 20 * 4, "h": 26})
    assert extract_from_tree(tree).font_candidates[0] == first


def test_font_key_strips_weight_suffix():
    assert font_key("IBM Plex Sans KR Regular") == font_key("IBM Plex Sans KR") == "ibmplexsanskr"
    assert font_key("Pretendardvariable") == "pretendard"
    assert font_key("Black Han Sans") == "blackhansans"
    assert pool_family("'Gothic A1 SemiBold', sans-serif") == "Gothic A1"
    assert pool_family("Pretendard, sans-serif") is None


def test_shape_and_density(dna):
    assert dna.radius == RadiusGrade.ROUND
    assert dna.shadow == ShadowGrade.STRONG
    assert dna.density == Density.LOOSE
    assert dna.source == DnaSource.URL and not dna.confirmed_by_user


def test_flat_sharp_page(tree_from_html):
    html = (
        '<section style="padding:24px"><h2 style="font-family:Inter">Docs</h2>'
        '<div style="border:1px solid #ddd;padding:8px"><p>a</p><p>b</p></div>'
        '<button style="background:#111;color:#fff;border:0;border-radius:0">Go</button></section>'
    )
    dna = extract_from_tree(tree_from_html(html))
    assert dna.font_class == FontClass.SANS
    assert dna.radius == RadiusGrade.SHARP
    assert dna.shadow == ShadowGrade.NONE
    assert dna.density == Density.TIGHT


def test_dna_has_no_layout_or_asset_fields(dna):
    dumped = dna.model_dump()
    for forbidden in ("layout", "sections", "logo", "images", "text", "copy", "icons"):
        assert forbidden not in dumped
    with pytest.raises(ValidationError):
        StyleDna.model_validate({**dumped, "logo": "logo.png"})
