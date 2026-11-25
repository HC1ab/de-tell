def test_space_grotesk_heading(run_signal):
    r = run_signal(
        "S06", "<h1 style=\"font-family:'Space Grotesk', sans-serif\">Build faster</h1><p>본문</p>"
    )
    assert r.strength == 1 and "Space Grotesk" in r.note and len(r.selectors) == 1


def test_variant_name_matches(run_signal):
    r = run_signal("S06", "<h2 style=\"font-family:'Geist Sans'\">제목</h2>")
    assert r.strength == 1


def test_template_font_in_body_only_is_clean(run_signal):
    r = run_signal("S06", '<h1 style="font-family:Georgia">제목</h1><p style="font-family:Syne">본문</p>')
    assert r.strength == 0


def test_other_heading_font_is_clean(run_signal):
    r = run_signal("S06", "<h1 style=\"font-family:'Gowun Batang'\">제목</h1>")
    assert r.strength == 0
