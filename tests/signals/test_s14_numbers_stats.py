def test_step_numbers_outside_ol(run_signal):
    html = "".join(f'<div><span style="font-size:48px">0{i}</span><h3>단계 {i}</h3></div>' for i in (1, 2, 3))
    r = run_signal("S14", html)
    assert r.strength == 1 and len(r.selectors) == 3


def test_small_step_labels_are_fine(run_signal):
    """#23: 10~16px 번호 라벨은 '큰 번호'가 아니다."""
    html = "".join(f"<div><span>0{i}</span><h3>단계 {i}</h3></div>" for i in (1, 2, 3))
    assert run_signal("S14", html).strength == 0


def test_step_numbers_inside_ol_are_fine(run_signal):
    html = "<ol>" + "".join(f"<li><span>0{i}</span> 단계</li>" for i in (1, 2, 3)) + "</ol>"
    assert run_signal("S14", html).strength == 0


def test_stats_banner(run_signal):
    stat = '<div><div style="font-size:40px;font-weight:700">{n}</div><div>{label}</div></div>'
    items = [("10,000+", "누적 사용자"), ("98%", "만족도"), ("24시간", "고객 지원")]
    html = (
        '<div style="display:flex;gap:40px">'
        + "".join(stat.format(n=n, label=lb) for n, lb in items)
        + "</div>"
    )
    r = run_signal("S14", html)
    assert r.strength == 1 and len(r.selectors) == 3


def test_small_numbers_in_a_row_are_not_stats(run_signal):
    stat = "<div><div>{n}</div><div>라벨</div></div>"
    html = (
        '<div style="display:flex;gap:40px">' + "".join(stat.format(n=n) for n in ("1", "2", "3")) + "</div>"
    )
    assert run_signal("S14", html).strength == 0


def test_two_steps_only(run_signal):
    html = "<span>01</span><p>a</p><span>02</span>"
    assert run_signal("S14", html).strength == 0
