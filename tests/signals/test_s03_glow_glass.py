GLOW = "box-shadow:0 0 24px rgba(99,102,241,.5)"
GLASS = "background:rgba(255,255,255,.08);backdrop-filter:blur(12px)"
PLAIN = "background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.1)"


def _cards(*styles: str) -> str:
    cards = "".join(
        f'<div style="width:300px;padding:24px;border-radius:16px;{s}"><h3>기능</h3><p>설명</p></div>'
        for s in styles
    )
    return f'<div style="display:flex;gap:24px">{cards}</div>'


def test_colored_glow_cards(run_signal):
    r = run_signal("S03", _cards(GLOW, GLOW, GLOW))
    assert r.strength == 1.0
    assert len(r.selectors) == 3


def test_glass_cards(run_signal):
    r = run_signal("S03", f'<div style="background:#0b0b1a">{_cards(GLASS, GLASS, PLAIN, PLAIN)}</div>')
    assert r.strength == 0.5
    assert "글래스 2개" in r.note


def test_one_of_four(run_signal):
    assert run_signal("S03", _cards(GLOW, PLAIN, PLAIN, PLAIN)).strength == 0.25


def test_neutral_shadow_is_not_glow(run_signal):
    assert run_signal("S03", _cards(PLAIN, PLAIN, PLAIN)).strength == 0


def test_small_blur_colored_shadow_is_not_glow(run_signal):
    assert run_signal("S03", _cards("box-shadow:0 2px 8px rgba(99,102,241,.4)")).strength == 0


def test_no_cards(run_signal):
    # 자식이 하나뿐인 버튼은 카드가 아니다
    html = f'<button style="{GLOW}">버튼</button>'
    assert run_signal("S03", html).strength == 0


def test_dark_tinted_shadow_is_not_glow(run_signal):
    # 남색·갈색 그림자는 색이 섞였어도 번지는 빛이 아니다 (#23)
    navy = "box-shadow:0 28px 64px rgba(40,59,104,.3)"
    brown = "box-shadow:0 10px 28px rgba(120,70,50,.35)"
    assert run_signal("S03", _cards(navy, brown)).strength == 0


def test_opaque_blur_is_not_glass(run_signal):
    # 거의 불투명한 배경에 블러만 걸린 고정 헤더류는 뒤가 비치지 않는다 (#23)
    opaque = "background:rgba(245,243,239,.85);backdrop-filter:blur(12px)"
    assert run_signal("S03", _cards(opaque, opaque)).strength == 0
