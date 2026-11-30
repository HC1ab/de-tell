def test_inter_everywhere_is_full(run_signal):
    r = run_signal(
        "S05",
        '<body style="font-family:Inter, sans-serif"><h1>제목</h1><p>본문입니다</p><p>둘째 문단</p></body>',
    )
    assert r.strength == 1 and "제목 Inter" in r.note and "본문 Inter" in r.note


def test_distinct_heading_font_is_half(run_signal):
    r = run_signal(
        "S05",
        '<body style="font-family:Inter"><h1 style="font-family:\'Gowun Batang\', serif">제목</h1><p>본문</p></body>',
    )
    assert r.strength == 0.5 and r.note.startswith("본문 Inter")


def test_tailwind_default_stack_counts(run_signal):
    stack = "ui-sans-serif, system-ui, sans-serif, 'Apple Color Emoji'"
    r = run_signal("S05", f'<body style="font-family:{stack}"><h2>제목</h2><p>본문</p></body>')
    assert r.strength == 1


def test_variant_name_matches(run_signal):
    r = run_signal("S05", "<body style=\"font-family:'Inter Variable'\"><p>본문</p></body>")
    assert r.strength == 1


def test_chosen_fonts_are_clean(run_signal):
    r = run_signal(
        "S05",
        '<body style="font-family:Pretendard, sans-serif"><h1 style="font-family:\'Gowun Batang\'">제목</h1>'
        "<p>본문</p></body>",
    )
    assert r.strength == 0


def test_korean_defaults_wait_for_23(run_signal):
    # korean_default_fonts가 비어 있는 동안 Noto Sans KR은 기본 글꼴로 보지 않는다 (#23)
    r = run_signal("S05", "<body style=\"font-family:'Noto Sans KR'\"><h1>제목</h1><p>본문</p></body>")
    assert r.strength == 0
