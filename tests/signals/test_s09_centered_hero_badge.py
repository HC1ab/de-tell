PILL = '<span style="display:inline-block;padding:4px 12px;border-radius:999px;background:#eef">✨ 새로운 기능 출시</span>'


def test_centered_hero_with_pill_badge(run_signal):
    r = run_signal(
        "S09",
        f'<section style="text-align:center"><div>{PILL}</div><h1>당신의 비즈니스를 성장시키세요</h1></section>',
    )
    assert r.strength == 1 and len(r.selectors) == 2


def test_badge_found_when_h1_is_wrapped(run_signal):
    r = run_signal(
        "S09", f'<section style="text-align:center">{PILL}<div><h1>제목</h1><p>설명</p></div></section>'
    )
    assert r.strength == 1


def test_centered_hero_without_badge_is_half(run_signal):
    r = run_signal("S09", '<section style="text-align:center"><p>작은 설명</p><h1>제목</h1></section>')
    assert r.strength == 0.5


def test_left_aligned_hero_is_clean(run_signal):
    r = run_signal("S09", f"<section>{PILL}<h1>왼쪽 정렬 제목</h1></section>")
    assert r.strength == 0


def test_square_label_is_not_a_badge(run_signal):
    label = '<span style="display:inline-block;padding:4px 12px;background:#eef">공지</span>'
    r = run_signal("S09", f'<section style="text-align:center">{label}<h1>제목</h1></section>')
    assert r.strength == 0.5


def test_h1_below_first_screen_is_ignored(run_signal):
    r = run_signal(
        "S09",
        f'<div style="height:1200px"></div><section style="text-align:center">{PILL}<h1>제목</h1></section>',
    )
    assert r.strength == 0
