UPPER = "text-transform:uppercase;font-size:12px;letter-spacing:0.1em"


def test_three_uppercase_labels(run_signal):
    labels = "".join(
        f'<div><p style="{UPPER}">label {i}</p><p>본문 문장입니다 길게</p></div>' for i in range(3)
    )
    r = run_signal("S08", f"<h1>제목</h1>{labels}")
    assert r.strength == 1 and "대문자" in r.note


def test_two_uppercase_labels_not_enough(run_signal):
    labels = "".join(f'<p style="{UPPER}">label {i}</p><p>본문</p>' for i in range(2))
    r = run_signal("S08", f"<div>{labels}</div><h1>제목</h1>")
    assert r.strength == 0


def test_korean_eyebrow_above_heading(run_signal):
    r = run_signal(
        "S08",
        '<section><p style="font-size:13px;margin:0 0 8px">우리의 서비스</p>'
        '<h2 style="font-size:36px;margin:0">더 나은 경험을 만듭니다</h2></section>',
    )
    assert r.strength == 1 and "눈썹" in r.note and len(r.selectors) == 1


def test_eyebrow_before_wrapper(run_signal):
    r = run_signal(
        "S08",
        '<section><span style="display:block;font-size:12px">FEATURES</span>'
        '<div><h2 style="font-size:32px;margin:0">기능 소개</h2><p>설명</p></div></section>',
    )
    assert r.strength == 1


def test_pill_badge_is_left_to_s09(run_signal):
    r = run_signal(
        "S08",
        '<section><span style="display:inline-block;font-size:12px;background:#eef;border-radius:999px">새 기능</span>'
        '<h1 style="font-size:48px;margin:0">제목</h1></section>',
    )
    assert r.strength == 0


def test_same_size_paragraph_is_not_eyebrow(run_signal):
    r = run_signal(
        "S08",
        '<section><p style="font-size:24px;margin:0">앞 문단</p><h2 style="font-size:28px;margin:0">제목</h2></section>',
    )
    assert r.strength == 0


def test_far_label_is_not_eyebrow(run_signal):
    r = run_signal(
        "S08",
        '<section><p style="font-size:12px;margin:0 0 120px">작은 글</p><h2 style="font-size:32px">제목</h2></section>',
    )
    assert r.strength == 0
