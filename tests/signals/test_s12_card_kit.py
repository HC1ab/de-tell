KIT = "border-radius:16px;box-shadow:0 4px 12px rgba(0,0,0,.08);background:#fff"


def _card(style):
    return f'<div style="width:300px;{style}"><h3>제목</h3><p>설명</p></div>'


def test_all_cards_share_radius_and_shadow(run_signal):
    r = run_signal("S12", _card(KIT) * 4)
    assert r.strength == 1 and len(r.selectors) == 4


def test_transparent_ring_layers_are_ignored(run_signal):
    ring = "0 0 #0000, 0 0 #0000, "
    a = "border-radius:16px;background:#fff;box-shadow:0 4px 12px rgba(0,0,0,.08)"
    b = f"border-radius:16px;background:#fff;box-shadow:{ring}0 4px 12px rgba(0,0,0,.08)"
    assert run_signal("S12", _card(a) * 2 + _card(b) * 2).strength == 1


def test_varied_cards(run_signal):
    html = (
        _card(KIT) + _card("border-radius:4px;background:#fee") + _card("border:2px solid #000") + _card(KIT)
    )
    assert run_signal("S12", html).strength == 0


def test_square_cards_are_not_a_kit(run_signal):
    assert run_signal("S12", _card("background:#f5f5f5") * 4).strength == 0


def test_too_few_cards(run_signal):
    assert run_signal("S12", _card(KIT) * 2).strength == 0
