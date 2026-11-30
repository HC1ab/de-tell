"""역할 팔레트 엔진 (#15). 완료 조건: 무드·메인 색 입력 조합 전부에서 대비 기준 충족 (FR-08)."""

import itertools

import pytest
from coloraide import Color

from worker.contracts.selection import Mood
from worker.contracts.tokens import TokenRole as R
from worker.tokens.palette import build_palette, variant_palettes
from worker.utils.color import contrast, delta_e, hue_in, to_oklch
from worker.utils.config import load_yaml
from worker.utils.style_axes import oklch_raw

MOODS = [None, *Mood]
NEUTRALS = (R.BACKGROUND, R.SURFACE, R.BORDER, R.TEXT_MUTED, R.TEXT)


def _oklch_hex(l, c, h):  # noqa: E741
    return Color("oklch", [l, c, h]).convert("srgb").fit().to_string(hex=True)


# 끝값(검정·흰색·대비가 가장 어려운 중간 회색·원색·노랑·보라)과 색상각 12 × 밝기 4 격자
MAIN_COLORS = [
    None,
    "#000000",
    "#ffffff",
    "#777777",
    "#ff0000",
    "#ffd400",
    "#00ff00",
    "#0000ff",
    "#6366f1",
    "#ffc0cb",
] + [_oklch_hex(l, 0.14, h) for h in range(0, 360, 30) for l in (0.3, 0.5, 0.7, 0.9)]  # noqa: E741


@pytest.mark.parametrize("scheme", [None, "dark"])
@pytest.mark.parametrize("mood", MOODS, ids=lambda m: m or "none")
def test_every_mood_and_main_color_meets_contrast(mood, scheme):
    for main in MAIN_COLORS:
        p = build_palette(mood=mood, main_color=main, scheme=scheme)
        assert p.passed, (mood, main, p.worst())
        if scheme:
            assert p.scheme == scheme
        if main:
            assert p.colors[R.PRIMARY] == Color(main).to_string(hex=True)  # 메인 색은 그대로
        for role in NEUTRALS:  # 순수 검정·흰색 대신 색조 있는 중립색 (S04)
            assert p.colors[role] not in ("#000000", "#ffffff"), (mood, main, role)


def test_body_and_large_text_thresholds():
    p = build_palette(mood=Mood.PASTEL)
    c = p.colors
    assert contrast(c[R.TEXT], c[R.BACKGROUND]) >= 4.5
    assert contrast(c[R.TEXT_MUTED], c[R.SURFACE]) >= 4.5
    assert contrast(c[R.PRIMARY], c[R.BACKGROUND]) >= 4.5  # 엔진이 고른 주색은 그대로 링크가 된다
    assert contrast(c[R.ACCENT], c[R.BACKGROUND]) >= 3.0
    assert p.derived["link"] == c[R.PRIMARY]


def test_light_main_color_keeps_light_page():
    """밝은 메인 색 때문에 사이트를 어둡게 뒤집지 않는다. 버튼 글자·링크 색을 따로 맞춘다."""
    p = build_palette(main_color="#ffd400")
    assert p.scheme == "light" and p.passed
    assert contrast(p.derived["on-primary"], "#ffd400") >= 4.5
    assert contrast(p.derived["link"], p.colors[R.BACKGROUND]) >= 4.5
    assert any("테두리" in n for n in p.notes)


def test_neutrals_are_tinted_toward_primary():
    p = build_palette(mood=Mood.WARM)
    min_c = load_yaml("palette.yaml")["neutral"]["chroma_min"]
    _, c, h, _ = oklch_raw(p.colors[R.BACKGROUND])  # 채도가 낮아도 색상각을 읽는다
    assert c >= min_c * 0.5  # 8비트 반올림 여유
    assert h is not None and h <= 110  # 따뜻한 쪽으로 물듦


@pytest.mark.parametrize(
    "mood, lo, hi",
    [(Mood.WARM, 20, 90), (Mood.CALM, 170, 260), (Mood.NATURAL, 60, 160)],
)
def test_mood_hue_range(mood, lo, hi):
    for brand in (None, "#0ea5e9", "#e11d48", "#16a34a"):
        p = build_palette(mood=mood, brand_color=brand)
        h = to_oklch(p.colors[R.PRIMARY]).h
        assert h is not None and lo - 3 <= h <= hi + 3, (mood, brand, h)


def test_mood_chroma_character():
    vivid = to_oklch(build_palette(mood=Mood.VIVID).colors[R.PRIMARY]).c
    calm = to_oklch(build_palette(mood=Mood.CALM).colors[R.PRIMARY]).c
    mono = to_oklch(build_palette(mood=Mood.MONO).colors[R.PRIMARY]).c
    assert vivid > calm > mono


def test_brand_color_kept_without_mood():
    p = build_palette(brand_color="#1f6f5c")
    assert delta_e(p.colors[R.PRIMARY], "#1f6f5c") < 3


@pytest.mark.parametrize("mood", MOODS, ids=lambda m: m or "none")
def test_purple_is_avoided_unless_user_chose_it(mood):
    p = build_palette(mood=mood, brand_color="#6366f1")  # Tailwind indigo-500 (S01)
    s01 = load_yaml("signals.yaml")["signals"]["S01"]["params"]
    for role in (R.PRIMARY, R.ACCENT):
        assert not hue_in(p.colors[role], s01["hue_min"], s01["hue_max"], s01["chroma_min"]), (mood, role)
    # 사용자가 직접 넣은 메인 색은 보라여도 유지 (사용자 선택 > AI 티 감소)
    assert build_palette(mood=mood, main_color="#6366f1").colors[R.PRIMARY] == "#6366f1"


def test_locked_colors_stay_and_partner_moves():
    locked = {R.BACKGROUND: "#f4f4f4", R.TEXT: "#8a8a8a"}  # 잠근 회색 글자는 4.5:1이 안 된다
    p = build_palette(mood=Mood.CALM, fixed=locked)
    assert p.colors[R.BACKGROUND] == "#f4f4f4" and p.colors[R.TEXT] == "#8a8a8a"
    assert not p.passed  # 둘 다 고정이면 맞출 수 없음을 그대로 알린다
    p = build_palette(mood=Mood.CALM, fixed={R.TEXT: "#8a8a8a"})
    assert p.colors[R.TEXT] == "#8a8a8a" and p.passed  # 바탕 쪽을 옮겨 맞춘다


@pytest.mark.parametrize("mood", MOODS, ids=lambda m: m or "none")
def test_three_variants_have_distinct_accents(mood):
    min_de = load_yaml("guards.yaml")["diversity"]["accent_delta_e_min"]
    for brand, main in [(None, None), ("#e11d48", None), (None, "#0ea5e9"), ("#888888", None)]:
        vs = variant_palettes(mood=mood, brand_color=brand, main_color=main)
        assert len(vs) == 3 and all(v.passed for v in vs)
        assert len({v.scheme for v in vs}) == 1
        for a, b in itertools.combinations(vs, 2):
            assert delta_e(a.colors[R.ACCENT], b.colors[R.ACCENT]) >= min_de, (mood, brand, main)


def test_bad_scheme_rejected():
    with pytest.raises(ValueError):
        build_palette(scheme="sepia")
