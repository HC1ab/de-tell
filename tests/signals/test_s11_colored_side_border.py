def _card(style):
    return f'<div style="width:300px;background:#fff;{style}"><h3>제목</h3><p>설명</p></div>'


def test_left_accent_border(run_signal):
    r = run_signal("S11", _card("border-left:4px solid #6366f1") * 3)
    assert r.strength == 1 and len(r.selectors) == 3


def test_top_accent_with_hairline_others(run_signal):
    r = run_signal("S11", _card("border:1px solid #e5e7eb;border-top:3px solid #10b981"))
    assert r.strength == 1


def test_gray_accent_is_not_colored(run_signal):
    r = run_signal("S11", _card("border-left:4px solid #9ca3af"))
    assert r.strength == 0


def test_full_colored_border_is_not_accent(run_signal):
    r = run_signal("S11", _card("border:3px solid #6366f1"))
    assert r.strength == 0


def test_ratio_over_cards(run_signal):
    r = run_signal("S11", _card("border-left:4px solid #6366f1") + _card("box-shadow:0 1px 2px #0002"))
    assert r.strength == 0.5
