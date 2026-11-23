def test_cliche_phrases(run_signal):
    html = (
        "<h1>혁신적인 AI로 업무를 손쉽게</h1><p>차원이 다른 경험을 해 보세요.</p><p>문의는 아래로 주세요.</p>"
    )
    r = run_signal("S17", html)
    assert r.strength == 1 and len(r.selectors) == 2
    assert "혁신적인" in r.note


def test_unsourced_percent(run_signal):
    r = run_signal("S17", "<p>고객 만족도 98%를 달성했습니다.</p>" + "<p>평범한 소개 문장입니다.</p>" * 4)
    assert r.strength == 1  # 5문장 중 1개 = 0.2 → 강도 1


def test_sourced_percent_is_fine(run_signal):
    r = run_signal("S17", "<p>재방문율 72% (2025년 자체 조사 기준)</p><p>평범한 소개 문장입니다.</p>")
    assert r.strength == 0


def test_plain_copy(run_signal):
    html = "<h1>동네 빵집 소금</h1><p>매일 아침 7시에 문을 엽니다.</p><p>주차는 건물 뒤편에 있어요.</p>"
    assert run_signal("S17", html).strength == 0


def test_strength_scales_with_ratio(run_signal):
    html = "<p>혁신적인 서비스입니다.</p>" + "<p>평범한 소개 문장입니다.</p>" * 9
    r = run_signal("S17", html)
    assert abs(r.strength - 0.5) < 1e-9  # 10문장 중 1개 = 0.1 / 0.2


def test_english_hype_words_case_insensitive(run_signal):
    html = "<h1>Supercharge your workflow</h1><p>Seamless AI-Powered tools.</p><p>평범한 소개 문장입니다.</p>"
    r = run_signal("S17", html)
    assert r.strength == 1 and len(r.selectors) == 2
