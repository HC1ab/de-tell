import pytest

from worker.utils import color, css


def test_oklch_and_hue():
    o = color.to_oklch("rgb(99, 102, 241)")  # Tailwind indigo-500
    assert 270 <= o.h <= 310 and o.c > 0.08
    assert color.hue_in("rgb(99, 102, 241)", 270, 310, min_chroma=0.08)
    assert color.to_oklch("rgb(136, 136, 136)").h is None  # 회색은 색상각 없음
    assert color.hue_in("rgb(255, 0, 40)", 330, 30)  # 360을 감싸는 범위


def test_contrast_and_alpha():
    assert color.contrast("rgb(0, 0, 0)", "rgb(255, 255, 255)") == pytest.approx(21, abs=0.01)
    # 반투명 글자는 배경에 합성해서 잰다
    assert color.contrast("rgba(0, 0, 0, 0.5)", "white") == pytest.approx(3.95, abs=0.1)
    assert not color.is_visible("rgba(0, 0, 0, 0)")
    assert not color.is_visible("transparent")


def test_delta_e_and_hex():
    assert color.delta_e("#6366f1", "#a855f7") == pytest.approx(12.1, abs=0.2)
    assert color.to_hex("rgba(99, 102, 241, 0.35)") == "#6366f1"
    assert color.to_hex("not a color") is None
    assert color.is_chromatic("rgb(99, 102, 241)") and not color.is_chromatic("rgb(30, 30, 30)")


def test_shadows():
    s = css.shadows("rgba(99, 102, 241, 0.35) 0px 0px 24px 0px, rgba(0, 0, 0, 0.1) 0px 1px 2px 0px inset")
    assert len(s) == 2
    assert s[0].color == "rgba(99, 102, 241, 0.35)" and s[0].blur == 24 and not s[0].inset
    assert s[1].y == 1 and s[1].inset
    assert css.shadows("none") == []


def test_fonts_and_px():
    assert css.font_families('"Noto Sans KR", Inter, sans-serif') == ["Noto Sans KR", "Inter", "sans-serif"]
    assert css.first_font("Inter, Arial") == "Inter"
    assert css.px("16px") == 16 and css.px("1.5em") is None


def test_card_like_and_radius(tree_from_html):
    tree = tree_from_html(
        '<div class="card" style="background:#fff;border-radius:12px"><h3>A</h3><p>B</p></div>'
        '<div class="plain"><h3>A</h3><p>B</p></div>'
    )
    card = next(n for n in tree.nodes if n.attrs.get("class") == "card")
    plain = next(n for n in tree.nodes if n.attrs.get("class") == "plain")
    assert css.is_card_like(card, len(tree.children(card.id)))
    assert not css.is_card_like(plain, len(tree.children(plain.id)))
    assert css.radius(card) == 12


def test_shadows_authored_token_format():
    # 토큰 값처럼 사람이 쓴 형식: 단위 없는 0, 색이 뒤, 이름 있는 색
    s = css.shadows("0 8px 24px rgba(0,0,0,.2)")[0]
    assert (s.x, s.y, s.blur, s.spread) == (0, 8, 24, 0) and s.color == "rgba(0,0,0,.2)"
    s = css.shadows("inset 0 0 0 1px #e5e7eb, 2px 2px black")
    assert s[0].inset and s[0].spread == 1 and s[0].color == "#e5e7eb"
    assert s[1].color == "black" and s[1].blur == 0


def test_inline_declarations_and_shorthands():
    from worker.utils.css import inline_decl, inline_declarations

    d = inline_declarations("Background: url(a;b.png) #fff; color: red !IMPORTANT; --Brand: #6d28d9; bad")
    assert d["background"].value == "url(a;b.png) #fff" and not d["background"].important
    assert d["color"].value == "red" and d["color"].important
    assert "--Brand" in d and "bad" not in d

    class N:
        attrs = {"style": "border: 1px solid #ddd; border-radius: 8px; font: 14px Georgia"}

    assert inline_decl(N, "border-left-color").value == "1px solid #ddd"
    assert inline_decl(N, "border-radius").value == "8px"
    assert inline_decl(N, "font-family").value == "14px Georgia"
    assert inline_decl(N, "background-color") is None
