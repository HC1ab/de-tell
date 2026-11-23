from worker.signals.base import CheckContext, load_config, registry

INDIGO = "#6366f1"  # Tailwind indigo-500
VIOLET = "#8b5cf6"  # violet-500
BLUE = "#2563eb"  # blue-600, 색상각 약 263° (경계 밖)
GREEN = "#15803d"


def _btn(color: str, text: str = "시작하기") -> str:
    return f'<button style="background:{color};color:#fff;border:0;padding:12px 20px">{text}</button>'


def test_all_buttons_indigo(run_signal):
    r = run_signal("S01", f"<main><h1>제목</h1>{_btn(INDIGO)}{_btn(VIOLET, '더 알아보기')}</main>")
    assert r.strength == 1.0
    assert len(r.selectors) == 2
    assert "보라" in r.note


def test_half_of_buttons(run_signal):
    r = run_signal("S01", f"<main>{_btn(INDIGO)}{_btn(GREEN)}</main>")
    assert r.strength == 0.5


def test_purple_link_text_and_gradient_button(run_signal):
    html = (
        f'<p>본문 <a href="#" style="color:{VIOLET}">링크</a></p>'
        f'<a href="#" style="background:linear-gradient(90deg,{INDIGO},#ec4899);color:#fff">버튼</a>'
    )
    assert run_signal("S01", html).strength == 1.0


def test_purple_badge_background_counts_as_accent(run_signal):
    html = f'<span style="background:{VIOLET};color:#fff;border-radius:999px">NEW</span>{_btn(GREEN)}'
    r = run_signal("S01", html)
    assert r.strength == 0.5
    assert "span" in r.selectors[0]


def test_blue_and_green_are_not_purple(run_signal):
    r = run_signal("S01", f'<main>{_btn(BLUE)}{_btn(GREEN)}<a href="#">기본 링크</a></main>')
    assert r.strength == 0
    assert r.selectors == []


def test_pale_lavender_surface_is_ignored(run_signal):
    # violet-50 배경은 채도가 낮아 강조 요소가 아니다
    html = f'<section style="background:#f5f3ff"><h2>소개</h2><p>내용</p>{_btn(GREEN)}</section>'
    assert run_signal("S01", html).strength == 0


def test_transparent_purple_is_ignored(run_signal):
    html = '<button style="background:rgba(99,102,241,0);color:#111;border:0">취소</button>'
    assert run_signal("S01", html).strength == 0


def test_no_candidates(run_signal):
    assert run_signal("S01", "<h1>제목</h1><p>본문만 있는 페이지</p>").strength == 0


def test_locked_button_is_excluded(tree_from_html):
    tree = tree_from_html(f'<div id="brand">{_btn(INDIGO)}</div>{_btn(GREEN)}')
    locked = next(n.selector for n in tree.nodes if n.attrs.get("id") == "brand")
    params = load_config()["signals"]["S01"]["params"]
    r = registry()["S01"](CheckContext(tree=tree, params=params, locked=[locked]))
    assert r.strength == 0
