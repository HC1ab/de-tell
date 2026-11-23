KEYFRAMES = "<style>@keyframes fadeUp{from{opacity:0;transform:translateY(20px)}to{opacity:1}}</style>"


def _section(inner="", style=""):
    return f'<section style="min-height:300px;{style}"><h2>섹션</h2>{inner}</section>'


def test_same_keyframes_on_every_section(run_signal):
    html = KEYFRAMES + _section(style="animation:fadeUp .6s both") * 4
    r = run_signal("S16", html)
    assert r.strength == 1 and len(r.selectors) == 4


def test_aos_attribute(run_signal):
    html = _section('<div data-aos="fade-up">내용</div>') * 3 + _section()
    r = run_signal("S16", html)
    assert r.strength == 0.75


def test_reveal_transition_on_blocks(run_signal):
    block = '<div style="height:150px;transition:opacity .8s, transform .8s">내용</div>'
    assert run_signal("S16", _section(block) * 3).strength == 1


def test_hover_transitions_are_ignored(run_signal):
    btn = '<button style="transition:all .2s">버튼</button>'
    assert run_signal("S16", _section(btn) * 4).strength == 0


def test_varied_motion(run_signal):
    html = (
        KEYFRAMES
        + "<style>@keyframes pop{from{transform:scale(.9)}}</style>"
        + _section(style="animation:fadeUp 1s")
        + _section(style="animation:pop 1s")
        + _section()
    )
    assert run_signal("S16", html).strength == 0


def test_div_sections_under_root_wrapper(run_signal):
    blocks = "".join(f'<div style="height:300px" data-aos="fade-up">블록 {i}</div>' for i in range(3))
    assert run_signal("S16", f'<div id="root"><main>{blocks}</main></div>').strength == 1
