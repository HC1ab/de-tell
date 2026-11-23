def _lucide(name):
    return f'<svg class="lucide lucide-{name} h-6 w-6" width="24" height="24"><circle cx="12" cy="12" r="10"/></svg>'


def test_emoji_icons_in_cards(run_signal):
    html = "".join(f"<div><div>{e}</div><h3>기능</h3></div>" for e in ("🚀", "⚡", "🔒"))
    r = run_signal("S15", html)
    assert r.strength == 1 and len(r.selectors) == 3


def test_emoji_leading_heading(run_signal):
    r = run_signal("S15", "<h2>🎉 이벤트 안내</h2><p>본문 😀 은 아이콘이 아님</p>")
    assert r.strength == 1 and len(r.selectors) == 1


def test_single_lucide_set(run_signal):
    html = "".join(_lucide(n) for n in ("check", "zap", "shield", "star"))
    assert run_signal("S15", html).strength == 1


def test_custom_svg_icons(run_signal):
    svg = '<svg width="24" height="24" class="ic"><rect width="20" height="20"/></svg>'
    assert run_signal("S15", svg * 4).strength == 0


def test_mixed_sets_below_share(run_signal):
    custom = '<svg width="24" height="24"><rect width="20" height="20"/></svg>'
    html = _lucide("a") + _lucide("b") + custom * 2
    assert run_signal("S15", html).strength == 0


def test_large_svg_is_not_an_icon(run_signal):
    big = '<svg class="lucide" width="400" height="300"><rect width="400" height="300"/></svg>'
    assert run_signal("S15", big).strength == 0
