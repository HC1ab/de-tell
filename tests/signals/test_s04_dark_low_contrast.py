BODY = "<h1>제목</h1><p>{t}</p><p>{t}</p><ul><li>{t}</li></ul>".format(
    t="서비스를 소개하는 본문 문장입니다. " * 3
)


def _page(body_bg: str, color: str, *, wrapper_bg: str | None = None) -> str:
    inner = f'<div style="background:{wrapper_bg};color:{color}">{BODY}</div>' if wrapper_bg else BODY
    return f'<html><body style="margin:0;background:{body_bg};color:{color}">{inner}</body></html>'


def test_readable_gray_body_is_fine(run_signal):
    # zinc-950 위 zinc-400: 회색이지만 대비 7:1을 넘어 또렷하다 (#23: 디자이너 다크 사이트 오탐)
    assert run_signal("S04", _page("#09090b", "#a1a1aa")).strength == 0


def test_transparent_text_is_ignored(run_signal):
    # 글자색이 완전 투명한 요소는 보이지 않으므로 본문으로 세지 않는다
    assert run_signal("S04", _page("#000000", "rgba(0,0,0,0)")).strength == 0


def test_dark_wrapper_with_low_contrast(run_signal):
    # body는 투명, 감싸는 div가 어두운 배경. 글자는 대비 7:1 미만의 푸른 회색
    # slate-950 배경 (slate-900 #0f172a는 L 0.208이라 초기값 0.2에 걸리지 않는다)
    r = run_signal("S04", _page("transparent", "#64748b", wrapper_bg="#020617"))
    assert r.strength == 1.0


def test_translucent_white_text_counts_as_gray(run_signal):
    assert run_signal("S04", _page("#000", "rgba(255,255,255,.55)")).strength == 1.0


def test_dark_page_with_bright_body_is_fine(run_signal):
    assert run_signal("S04", _page("#0a0a0a", "#fafafa")).strength == 0


def test_dark_page_with_tinted_off_white_is_fine(run_signal):
    # 색조 있는 밝은 중립색 (8절 S04 수정 방향)
    assert run_signal("S04", _page("#1c1917", "#e7e5e4")).strength == 0


def test_light_page_is_not_dark_mode(run_signal):
    r = run_signal("S04", _page("#ffffff", "#9ca3af"))
    assert r.strength == 0
    assert r.selectors == []


def test_empty_page(run_signal):
    assert run_signal("S04", "<html><body style='background:#000'></body></html>").strength == 0
