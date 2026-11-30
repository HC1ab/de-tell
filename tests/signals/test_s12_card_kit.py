KIT = "border-radius:16px;box-shadow:0 4px 12px rgba(0,0,0,.08);background:#fff"


def _card(style):
    return f'<div style="width:300px;min-height:160px;{style}"><h3>제목</h3><p>설명</p></div>'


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
        _card(KIT)
        + _card("border-radius:24px;background:#fee")
        + _card("border-radius:10px;border:2px solid #000")
        + _card("border:2px solid #000")
    )
    assert run_signal("S12", html).strength == 0


def test_square_cards_are_not_a_kit(run_signal):
    assert run_signal("S12", _card("background:#f5f5f5") * 4).strength == 0


def test_too_few_cards(run_signal):
    assert run_signal("S12", _card(KIT) * 2).strength == 0


def test_border_only_kit_counts(run_signal):
    """#23: 사람은 그림자 없이 같은 모서리 + 테두리만 같은 카드도 키트로 봤다."""
    r = run_signal("S12", _card("border-radius:16px;border:1px solid #e5e5e5") * 3)
    assert r.strength == 1 and "그림자" not in r.note


def test_buttons_do_not_dilute_the_kit(run_signal):
    """#23: 작은 버튼·배지는 카드로 세지 않는다."""
    btn = '<a style="display:inline-block;padding:8px 16px;border-radius:6px;background:#eee"><b>a</b><i>b</i></a>'
    assert run_signal("S12", _card(KIT) * 3 + btn * 6).strength == 1


def test_small_radius_is_not_a_kit(run_signal):
    """#23: 6~8px 모서리는 눈에 띄는 키트로 보지 않았다."""
    assert run_signal("S12", _card("border-radius:6px;background:#f5f5f5") * 4).strength == 0
