PURPLE_PINK = "linear-gradient(135deg, #6366f1, #ec4899)"
TEXT_GRADIENT = (
    f"background:{PURPLE_PINK};-webkit-background-clip:text;background-clip:text;color:transparent"
)


def _section(style: str = "", body: str = "<h2>제목</h2><p>내용</p>") -> str:
    return f'<section style="padding:40px;{style}">{body}</section>'


def test_text_gradient_has_min_strength(run_signal):
    buttons = "".join('<button style="background:#111;color:#fff">버튼</button>' for _ in range(6))
    r = run_signal("S02", f'<h1 style="{TEXT_GRADIENT}">당신의 비즈니스를</h1>{buttons}')
    assert r.strength >= 0.5
    assert any("h1" in s for s in r.selectors)


def test_hero_and_button_gradients(run_signal):
    html = (
        _section(
            f"background:{PURPLE_PINK}",
            f'<h1>히어로</h1><a href="#" style="background:{PURPLE_PINK}">시작</a>',
        )
        + _section()
        + _section()
    )
    r = run_signal("S02", html)
    # 그라데이션 2개 (히어로 섹션, 버튼) / 섹션 3 + 버튼 1
    assert r.strength == 0.5
    assert len(r.selectors) == 2


def test_pseudo_element_blob_counts(run_signal):
    html = (
        "<style>.hero::before{content:'';position:absolute;inset:0;background:radial-gradient(circle,#8b5cf6,transparent)}</style>"
        + _section("position:relative", "<h1 class='hero'>히어로</h1>")
    )
    r = run_signal("S02", html)
    assert r.strength > 0
    assert any("h1" in s for s in r.selectors)


def test_achromatic_overlay_is_ignored(run_signal):
    overlay = "linear-gradient(rgba(0,0,0,.6), rgba(0,0,0,0))"
    assert run_signal("S02", _section(f"background:{overlay}") + _section()).strength == 0


def test_no_gradient(run_signal):
    html = _section("background:#f4f1ea") + '<button style="background:#1f6f5c;color:#fff">문의</button>'
    r = run_signal("S02", html)
    assert r.strength == 0
    assert r.selectors == []
