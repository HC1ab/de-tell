"""후보 신호 C01~C15 (unslop·빌더 조사·Humanizer·UI UX Pro Max·Diagram Design, 점수 미포함)."""

import pytest

from worker.signals.base import CheckContext, diagnose, load_config
from worker.signals.candidates import CANDIDATES, run_candidates


@pytest.fixture
def run_c(tree_from_html):
    def run(cid, html):
        params = load_config()["candidates"][cid]["params"]
        return CANDIDATES[cid](CheckContext(tree=tree_from_html(html), params=params))

    return run


def test_every_candidate_has_a_checker():
    assert set(load_config()["candidates"]) == set(CANDIDATES)


def test_candidates_do_not_change_score(tree_from_html):
    tree = tree_from_html('<button style="border-radius:999px;background:#eee;padding:8px">버튼</button>')
    d = diagnose(tree)
    assert all(s.id.startswith("S") for s in d.signals)
    assert set(run_candidates(tree)) == set(CANDIDATES)


PILL = '<span style="display:inline-block;padding:4px 12px;background:#eef;border-radius:{r}">라벨</span>'


def test_c01_pills_everywhere(run_c):
    assert run_c("C01", PILL.format(r="999px") * 5).strength == 1


def test_c01_mostly_soft_corners(run_c):
    assert run_c("C01", PILL.format(r="6px") * 4 + PILL.format(r="999px")).strength == 0.2


def test_c01_too_few(run_c):
    assert run_c("C01", PILL.format(r="999px") * 3).strength == 0


def _btn(color):
    return f'<button style="background:{color};color:#fff">버튼</button>'


def test_c02_rainbow_buttons(run_c):
    assert run_c("C02", "".join(_btn(c) for c in ("#6366f1", "#10b981", "#f59e0b", "#ef4444"))).strength == 1


def test_c02_one_brand_color(run_c):
    assert run_c("C02", _btn("#1d4ed8") * 3 + _btn("#2563eb")).strength == 0


def test_c03_black_weight_headlines(run_c):
    html = '<h1 style="font-weight:900;font-size:48px">제목</h1><h2 style="font-weight:800;font-size:32px">소제목</h2>'
    assert run_c("C03", html).strength == 1


def test_c03_normal_bold(run_c):
    assert run_c("C03", '<h1 style="font-size:48px">기본 굵기 700 제목</h1>').strength == 0


def test_c04_decorative_motion(run_c):
    html = (
        '<span class="animate-pulse">●</span>'
        + '<a class="transition-all hover:scale-105" href="#">링크</a>' * 2
    )
    assert run_c("C04", html).strength == 0.5


def test_c04_none(run_c):
    assert run_c("C04", '<a class="underline" href="#">링크</a>').strength == 0


def test_c05_blurred_blob(run_c):
    blob = '<div style="width:300px;height:300px;background:#a855f7;filter:blur(80px)"></div>'
    assert run_c("C05", blob * 2).strength == 1


def test_c05_photo_is_not_blob(run_c):
    assert run_c("C05", '<div style="width:300px;height:300px;background:#ddd"></div>').strength == 0


def test_c06_off_grid(run_c):
    html = '<div style="padding:13px;margin-top:7px">a</div><div style="padding:16px">b</div>'
    r = run_c("C06", html)
    assert 0 < r.strength < 1


def test_c06_on_grid(run_c):
    assert run_c("C06", '<div style="padding:16px 24px;margin:8px 0">a</div>').strength == 0


def _ko(font, n=5):
    return "".join(f'<p style="font-family:{font}">한글 문구 {i}번입니다</p>' for i in range(n))


def test_c07_latin_only_font(run_c):
    r = run_c("C07", _ko("'PP Mori', 'Crimson Pro', serif"))
    assert r.strength == 1 and len(r.selectors) == 5


def test_c07_korean_font_in_stack(run_c):
    assert run_c("C07", _ko("Inter, Pretendard, sans-serif")).strength == 0
    assert run_c("C07", _ko("'Noto Sans KR', sans-serif")).strength == 0


def test_c07_too_little_korean(run_c):
    assert run_c("C07", _ko("Inter", n=3)).strength == 0


PANEL = (
    '<div style="width:1160px;margin:24px auto;height:400px;border-radius:24px;background:#f6ebd4">섹션</div>'
)


def test_c08_slide_stack(run_c):
    r = run_c("C08", PANEL * 3)
    assert r.strength == 1 and len(r.selectors) == 3


def test_c08_full_bleed_sections(run_c):
    full = '<section style="height:400px;background:#f6ebd4">섹션</section>'
    assert run_c("C08", full * 4).strength == 0


def test_c08_two_panels_not_enough(run_c):
    assert run_c("C08", PANEL * 2).strength == 0


BODY = "<p>" + "가나다라마바사 " * 50 + "</p>"  # 400자


def test_c09_dashes_everywhere(run_c):
    assert run_c("C09", BODY + "<p>빠르게 — 쉽게 — 안전하게</p>").strength > 0


def test_c09_one_dash_is_human(run_c):
    assert run_c("C09", BODY + "<p>빠르게 — 쉽게</p>").strength == 0


def test_c10_contrast_frame(run_c):
    html = "<p>단순한 도구가 아니라 파트너입니다</p><p>It's not just a tool</p><p>기능에 그치지 않습니다</p>"
    assert run_c("C10", html).strength == 1


def test_c10_plain_copy(run_c):
    assert run_c("C10", "<p>예약은 전화로 받습니다</p>").strength == 0


def test_c11_arrow_buttons(run_c):
    html = '<a href="#">시작하기 →</a><button>더 보기 ›</button><h2>사례 ↗</h2>'
    assert run_c("C11", html).strength == 1


def test_c11_arrow_in_body_text_ignored(run_c):
    assert run_c("C11", "<p>서울 → 부산 노선</p>").strength == 0


CTA = (
    '<section style="height:1400px">기능</section>'
    '<section style="height:300px;background:{bg};text-align:center">'
    '<h2>지금 시작하세요</h2><a href="#">무료로 시작</a></section>'
    '<footer style="height:200px">푸터</footer>'
)


def test_c12_colored_cta_band(run_c):
    assert run_c("C12", CTA.format(bg="#4f46e5")).strength == 1


def test_c12_plain_closing_section(run_c):
    assert run_c("C12", CTA.format(bg="#ffffff")).strength == 0


def test_c13_hover_lift(run_c):
    html = '<div class="hover:-translate-y-1 hover:shadow-lg">카드</div>' * 4
    assert run_c("C13", html).strength == 1


def test_c13_none(run_c):
    assert run_c("C13", '<div class="p-4">카드</div>').strength == 0


def _card(r):
    return f'<div style="width:200px;height:200px;border:1px solid #ddd;border-radius:{r}"><h3>제목</h3><p>내용</p></div>'


def test_c14_rounded_2xl_cards(run_c):
    assert run_c("C14", _card("16px") * 3).strength == 1


def test_c14_tight_corners(run_c):
    assert run_c("C14", _card("8px") * 3).strength == 0


def test_c15_mono_labels(run_c):
    html = "<p style=\"font-family:'JetBrains Mono',monospace\">라벨</p><p>본문</p>"
    assert run_c("C15", html).strength == 1  # 50% ≥ full_share 0.2


def test_c15_code_block_is_fine(run_c):
    assert run_c("C15", "<p>설치</p><pre><code>npm i</code></pre>").strength == 0


def test_c09_number_ranges_are_not_dashes(run_c):
    assert run_c("C09", BODY + "<p>2020–2024 프로젝트</p><p>3–5만 원</p><p>10 — 20명</p>").strength == 0


def test_c11_breadcrumb_ignored(run_c):
    html = '<nav><a href="#">홈 ›</a><a href="#">서비스 ›</a><a href="#">소개 ›</a></nav>'
    assert run_c("C11", html).strength == 0


def test_c15_monotype_is_not_mono(run_c):
    assert run_c("C15", "<p style=\"font-family:'Monotype Corsiva'\">라벨</p><p>본문</p>").strength == 0
