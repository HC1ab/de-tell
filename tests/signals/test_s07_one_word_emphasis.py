def test_italic_colored_word(run_signal):
    r = run_signal(
        "S07",
        '<h1>Build <em style="color:#7c3aed">faster</em> with our amazing platform</h1>',
    )
    assert r.strength == 1 and "기울임" in r.note and "색" in r.note


def test_gradient_text_word(run_signal):
    span = (
        '<span style="background-image:linear-gradient(90deg,#f0f,#0ff);'
        '-webkit-background-clip:text;background-clip:text;color:transparent">성장</span>'
    )
    r = run_signal("S07", f"<h2>당신의 비즈니스를 {span}시키는 가장 빠른 방법</h2>")
    assert r.strength == 1


def test_ratio_counts_headings(run_signal):
    r = run_signal(
        "S07",
        '<h1>우리는 <span style="color:red">빠르게</span> 만듭니다 정말로요</h1><h2>평범한 소제목입니다</h2>',
    )
    assert r.strength == 0.5


def test_whole_heading_color_is_clean(run_signal):
    r = run_signal("S07", '<h1><span style="color:#7c3aed">전체가 같은 색인 제목</span></h1>')
    assert r.strength == 0


def test_bold_only_is_clean(run_signal):
    r = run_signal("S07", "<h1>굵기만 <strong>다른</strong> 강조는 괜찮아요 여기서는</h1>")
    assert r.strength == 0


def test_h3_is_ignored(run_signal):
    r = run_signal("S07", '<h3>작은 <em style="color:red">강조</em> 제목은 보지 않아요</h3>')
    assert r.strength == 0
