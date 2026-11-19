ICON = '<svg width="24" height="24"><circle cx="12" cy="12" r="10"/></svg>'
GRID = '<div style="display:grid;grid-template-columns:repeat({n},1fr);gap:24px">{cards}</div>'


def _cards(n, inner):
    return GRID.format(n=n, cards=inner * n)


def test_three_icon_cards(run_signal):
    r = run_signal(
        "S10", _cards(3, f"<div>{ICON}<h3>빠른 속도</h3><p>몇 초 만에 결과를 받아 보세요.</p></div>")
    )
    assert r.strength == 1 and len(r.selectors) == 3


def test_six_cards_in_three_columns_is_one_group(run_signal):
    r = run_signal("S10", _cards(3, f"<div>{ICON}<h3>제목</h3><p>설명 문단입니다.</p></div>" * 2))
    assert r.strength == 1 and len(r.selectors) == 6


def test_cards_without_icons(run_signal):
    r = run_signal("S10", _cards(3, "<div><h3>제목</h3><p>설명 문단입니다.</p></div>"))
    assert r.strength == 0


def test_icon_beside_heading_is_not_on_top(run_signal):
    card = f'<div><div style="display:flex;gap:8px"><h3 style="margin:0">제목</h3>{ICON}</div><p>설명 문단입니다.</p></div>'
    r = run_signal("S10", _cards(3, card))
    assert r.strength == 0


def test_five_columns_is_not_the_pattern(run_signal):
    r = run_signal("S10", _cards(5, f"<div>{ICON}<h3>제목</h3><p>설명 문단입니다.</p></div>"))
    assert r.strength == 0


def test_unequal_widths(run_signal):
    html = (
        '<div style="display:grid;grid-template-columns:2fr 1fr 1fr">'
        + f"<div>{ICON}<h3>제목</h3><p>설명 문단입니다.</p></div>" * 3
        + "</div>"
    )
    assert run_signal("S10", html).strength == 0


def test_one_emphasized_card_counts_as_mitigated(run_signal):
    plain = f'<div style="background:#fff">{ICON}<h3>제목</h3><p>설명 문단입니다.</p></div>'
    loud = f'<div style="background:#111;color:#fff">{ICON}<h3>제목</h3><p>설명 문단입니다.</p></div>'
    html = GRID.format(n=3, cards=loud + plain * 2)
    assert run_signal("S10", html).strength == 0.5
