import io

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from worker.contracts.dna import DnaSource
from worker.contracts.style import Density, FontClass, RadiusGrade, ShadowGrade
from worker.reference.from_screenshot import (
    extract_from_screenshots,
    extract_palette,
    oklab_to_srgb,
    srgb_to_oklab,
)
from worker.reference.vision import parse_verdict
from worker.utils.color import delta_e

CREAM, TERRACOTTA, INK, TEAL = "#f6f1e7", "#b4532a", "#2a2420", "#1f6f5c"


def _png(blocks: list[tuple[str, tuple[int, int, int, int]]], bg: str = CREAM, size=(600, 400)) -> bytes:
    img = Image.new("RGB", size, bg)
    d = ImageDraw.Draw(img)
    for color, box in blocks:
        d.rectangle(box, fill=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


SHOT = _png(
    [
        (TERRACOTTA, (40, 40, 240, 120)),  # 버튼·배너 ≈ 6.7%
        (INK, (40, 160, 560, 200)),  # 글자 줄 ≈ 8.7%
        (INK, (40, 220, 400, 240)),
        (TEAL, (420, 300, 560, 360)),  # ≈ 3.5%
    ]
)


def _near(palette, hex_):
    return min(palette, key=lambda c: delta_e(c.hex, hex_))


def test_oklab_roundtrip():
    rgb = np.array([[246, 241, 231], [180, 83, 42], [0, 0, 0], [255, 255, 255]], dtype=float)
    assert np.allclose(oklab_to_srgb(srgb_to_oklab(rgb)), rgb, atol=1)


def test_palette_colors_roles_and_area():
    palette, whitespace = extract_palette([SHOT])
    roles = {c.role: c for c in palette}
    assert delta_e(roles["background"].hex, CREAM) < 3
    assert delta_e(roles["text"].hex, INK) < 3
    assert delta_e(roles["primary"].hex, TERRACOTTA) < 3
    assert delta_e(roles["accent"].hex, TEAL) < 3
    assert roles["background"].area == pytest.approx(0.776, abs=0.02)
    assert whitespace == pytest.approx(roles["background"].area, abs=1e-3)


def test_deterministic_and_multiple_images():
    other = _png([(TEAL, (0, 0, 600, 200))])
    a = extract_palette([SHOT, other])[0]
    b = extract_palette([SHOT, other])[0]
    assert [(c.hex, c.area) for c in a] == [(c.hex, c.area) for c in b]
    # 두 번째 장의 큰 청록 면이 면적에 반영된다
    assert _near(a, TEAL).area > 0.2


def test_dna_without_llm_leaves_font_and_shape_empty(monkeypatch):
    # judge=None이면 공용 설정(.env)의 LLM을 찾는다. 로컬 .env에 키가 있어도 실제로 부르지 않게 비운다
    from common.settings import get_settings

    monkeypatch.setattr(get_settings(), "llm_provider", "")
    dna = extract_from_screenshots([SHOT], judge=None)
    assert dna.source == DnaSource.SCREENSHOT
    assert dna.font_class is None and dna.radius is None and dna.shadow is None
    assert dna.density == Density.LOOSE  # 배경 비율 약 78%


def test_dna_with_vision_judge():
    calls = []

    def fake_llm(prompt, images):
        calls.append(len(images))
        return '판정 결과: {"font_class": "serif", "radius": 2, "shadow": 1, "confidence": 0.7}'

    dna = extract_from_screenshots([SHOT, SHOT], judge=fake_llm)
    assert calls == [2]
    assert (
        dna.font_class == FontClass.SERIF
        and dna.radius == RadiusGrade.ROUND
        and dna.shadow == ShadowGrade.LIGHT
    )
    assert dna.font_candidates and all(
        f in {"Gowun Batang", "Nanum Myeongjo", "Hahmlet"} for f in dna.font_candidates
    )


def test_bad_llm_answer_is_retried_then_dropped():
    answers = iter(["모르겠어요", '{"font_class": "comic"}', "{}"])
    dna = extract_from_screenshots([SHOT], judge=lambda p, i: next(answers))
    assert dna.font_class is None  # 형식 위반 2번 뒤 빈 판정 → 비움


def test_parse_verdict():
    assert parse_verdict('{"font_class": "sans", "radius": 0}').radius == RadiusGrade.SHARP
    assert parse_verdict("no json") is None
    assert parse_verdict('{"radius": 7}') is None


def test_image_count_limits():
    with pytest.raises(ValueError):
        extract_from_screenshots([])
    with pytest.raises(ValueError):
        extract_from_screenshots([SHOT] * 4)


@pytest.mark.parametrize("size", [11, 13, 16, 20])
def test_thin_antialiased_text_color_survives_downsampling(size):
    """큰 스크린샷을 줄일 때 보간하면 얇은 글자 획의 순수한 색이 사라진다 (CI Linux에서 실패한 원인).

    플랫폼 글꼴과 상관없이 재현하려고 Pillow로 안티에일리어싱 글자를 직접 그린다. 이미지가 표본 픽셀 수보다 커서
    축소가 일어난다.
    """
    img = Image.new("RGB", (900, 700), CREAM)
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=size)
    for y in range(20, 460, size + 6):
        d.text((20, y), "Slow coffee roastery since 1998 small batch beans", fill=INK, font=font)
    d.rectangle((0, 500, 900, 700), fill=TEAL)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    palette, _ = extract_palette([buf.getvalue()])
    assert min(delta_e(c.hex, INK) for c in palette) < 8, [c.hex for c in palette]


def test_matches_url_palette_on_rendered_page(_browser):
    """13절 정확도: 같은 페이지를 URL로 뽑은 주요 색과 스크린샷으로 뽑은 주요 색 상위 5개 일치율 80% 이상."""
    from worker.collector.schema import DESKTOP
    from worker.collector.snapshot import extract_tree
    from worker.utils.palette import tree_palette

    html = (
        f'<body style="margin:0;background:{CREAM};color:{INK};font-size:28px">'
        f'<section style="padding:60px"><h1>Slow coffee</h1><p>{"A small roastery. " * 6}</p>'
        f'<a href="#" style="display:inline-block;background:{TERRACOTTA};color:#fff;padding:24px 64px">Visit</a></section>'
        f'<section style="background:{TEAL};height:200px"></section>'
        f'<section style="background:#efe6d8;height:300px"></section></body>'
    )
    ctx = _browser.new_context(
        viewport={"width": DESKTOP.width, "height": DESKTOP.height}, device_scale_factor=1
    )
    page = ctx.new_page()
    page.set_content(html)
    tree = extract_tree(page, DESKTOP, "about:test")
    shot = page.screenshot(full_page=True)
    ctx.close()

    url_top = [e.hex for e in tree_palette(tree)][:5]
    shot_top = [c.hex for c in extract_palette([shot])[0]][:5]
    matched = sum(1 for h in url_top if any(delta_e(h, s) < 8 for s in shot_top))
    assert matched / len(url_top) >= 0.8, (url_top, shot_top)
