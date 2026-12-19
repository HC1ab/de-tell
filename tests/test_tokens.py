"""토큰 묶기와 CSS 패치 (#25). 실제 Chromium으로 렌더해 패치가 원본 규칙을 이기고 보존 검증을 통과하는지 본다."""

from pathlib import Path

import pytest

pytest.importorskip("playwright")

from worker.collector.render import Renderer, style_diff  # noqa: E402
from worker.collector.schema import DESKTOP  # noqa: E402
from worker.collector.snapshot import capture_url  # noqa: E402
from worker.contracts.selection import Locks  # noqa: E402
from worker.contracts.tokens import Cause, CauseType, TokenRole, Variant  # noqa: E402
from worker.guards.preserve import check_preservation  # noqa: E402
from worker.tokens.bind import bind_tokens  # noqa: E402
from worker.tokens.patch import build_patch  # noqa: E402

R = TokenRole
FIXTURES = Path(__file__).parent / "fixtures" / "collector"
S01 = [Cause(type=CauseType.SIGNAL, id="S01")]

PAGE = """<html><head><style>
  body { margin: 0; background: #faf7f2; color: #222222; font-family: Georgia, serif; }
  h1, h2 { font-family: Arial, sans-serif; }
  #main .hero .btn { display: inline-block; padding: 12px 20px; background: #6d28d9; color: #ffffff; border-radius: 8px; }
  .muted { color: #8a8a8a; }
  .card { width: 300px; padding: 16px; background: #ffffff; border: 1px solid #dddddd; border-radius: 12px;
          box-shadow: 0 2px 6px rgba(0, 0, 0, 0.1); }
</style></head><body>
<main id="main">
  <section class="hero"><h1>동네 빵집</h1><p>매일 아침 굽는 빵</p><a class="btn" href="#order">주문하기</a></section>
  <section class="cards">
    <div class="card"><h2>식빵</h2><p class="muted">4,000원</p></div>
    <div class="card"><h2>바게트</h2><p class="muted">3,500원</p></div>
  </section>
  <section id="brand"><h2>우리 이야기</h2><p>삼십 년 된 가게</p></section>
</main></body></html>"""


@pytest.fixture(scope="module")
def renderer(_browser):
    with Renderer(allow_private=True, browser=_browser) as r:
        yield r


def _render(renderer, css: str = ""):
    return renderer.render_html(PAGE, None, DESKTOP, css).tree


def _node(tree, text: str):
    return next(n for n in tree.nodes if n.text == text)


def _variant(tokens: dict[TokenRole, str], causes: dict | None = None) -> Variant:
    return Variant(
        label="balanced",
        probability=0.4,
        tokens=tokens,
        causes={r: S01 for r in tokens} if causes is None else causes,
    )


def test_bind_roles_and_selectors(renderer):
    tree = _render(renderer)
    ts = bind_tokens(tree)
    t = ts.tokens
    assert t[R.BACKGROUND].value == "#faf7f2"
    assert t[R.PRIMARY].value == "#6d28d9"  # 버튼 배경색이 주색
    assert t[R.TEXT_MUTED].value == "#8a8a8a"
    assert t[R.BORDER].value == "#dddddd"
    assert t[R.FONT_HEADING].value.startswith("Arial") and t[R.FONT_BODY].value.startswith("Georgia")
    assert t[R.RADIUS_CARD].value == "12px" and t[R.RADIUS_BUTTON].value == "8px"
    assert t[R.SHADOW_CARD].value.startswith("rgba(0, 0, 0, 0.1)")
    btn = _node(tree, "주문하기").selector
    assert btn in t[R.PRIMARY].selectors and btn in t[R.RADIUS_BUTTON].selectors
    assert len(t[R.RADIUS_CARD].selectors) == 2
    assert not any(tok.locked for tok in t.values())
    dtcg = ts.to_dtcg()
    assert dtcg["color"]["primary"] == {"$type": "color", "$value": "#6d28d9"}
    assert dtcg["radius"]["card"]["$type"] == "dimension"


def test_locked_color_and_selector(renderer):
    tree = _render(renderer)
    ts = bind_tokens(tree, Locks(colors=["#6D28D9"], selectors=["#brand"]))
    assert ts.tokens[R.PRIMARY].locked
    brand = {n.selector for n in tree.nodes if n.selector.startswith("#brand")}
    assert all(not (set(t.selectors) & brand) for t in ts.tokens.values())


def test_patch_overrides_higher_specificity_rules(renderer):
    tree = _render(renderer)
    ts = bind_tokens(tree)
    variant = _variant(
        {R.PRIMARY: "#1f6f5c", R.RADIUS_CARD: "4px", R.FONT_HEADING: "Detell Test Sans, sans-serif"}
    )
    patch = build_patch(tree, ts, variant, Locks())
    assert "!important" not in patch.css
    after = _render(renderer, patch.css)
    # 원본의 '#main .hero .btn' 규칙보다 우선한다
    assert _node(after, "주문하기").styles["background-color"] == "rgb(31, 111, 92)"
    assert _node(after, "식빵").styles["font-family"].strip('"').startswith("Detell Test Sans")
    card = next(n for n in after.nodes if "card" in n.attrs.get("class", "").split())
    assert card.styles["border-top-left-radius"] == "4px"
    # 묶이지 않은 값(본문 글꼴, 배경)은 그대로
    assert _node(after, "4,000원").styles["font-family"].startswith("Georgia")
    changed = {(c.property, c.after) for c in patch.changes}
    assert ("background-color", "#1f6f5c") in changed and all(c.cause.id == "S01" for c in patch.changes)
    # 패치 대상이 아닌 요소는 글꼴이 바뀐 자식 때문에 크기만 달라질 수 있다
    targets = {c.selector for c in patch.changes}
    for sel, props in style_diff(tree, after).items():
        assert sel in targets or set(props) <= {"width", "height"}, (sel, props)


def test_patch_skips_locked_unchanged_and_causeless(renderer):
    tree = _render(renderer)
    ts = bind_tokens(tree, Locks(colors=["#6d28d9"]))
    variant = _variant(
        {R.PRIMARY: "#1f6f5c", R.BACKGROUND: "#faf7f2", R.BORDER: "#cccccc"},
        causes={R.PRIMARY: S01, R.BACKGROUND: S01},  # 테두리는 원인 없음 → 버림
    )
    patch = build_patch(tree, ts, variant, Locks(colors=["#6d28d9"]))
    assert patch.css == "" and patch.changes == []


def test_locked_section_keeps_inherited_values(renderer):
    tree = _render(renderer)
    locks = Locks(selectors=["#brand"])
    ts = bind_tokens(tree, locks)
    patch = build_patch(tree, ts, _variant({R.TEXT: "#2b2b40", R.FONT_BODY: "Pretendard, sans-serif"}), locks)
    after = _render(renderer, patch.css)
    assert _node(after, "매일 아침 굽는 빵").styles["color"] == "rgb(43, 43, 64)"
    kept = _node(after, "삼십 년 된 가게")
    assert kept.styles["color"] == "rgb(34, 34, 34)" and kept.styles["font-family"].startswith("Georgia")
    assert not any(c.selector.startswith("#brand") for c in patch.changes)


def test_landing_patch_passes_preservation(_browser, renderer):
    """3주차 완료 조건: 작은 사이트 하나로 패치 적용 → 보존 검증 통과, 패치를 빼면 원본 그대로."""
    snap = capture_url((FIXTURES / "landing.html").resolve().as_uri(), allow_private=True, browser=_browser)
    desktop = snap.captures["desktop"].tree
    ts = bind_tokens(desktop)
    variant = _variant(
        {
            R.BACKGROUND: "#f6f3ee",
            R.TEXT: "#1d1b16",
            R.TEXT_MUTED: "#5c574e",
            R.PRIMARY: "#1f6f5c",
            R.RADIUS_CARD: "6px",
            R.SHADOW_CARD: "none",
            R.FONT_HEADING: "Detell Test Sans, sans-serif",
        }
    )
    patch = build_patch(desktop, ts, variant, Locks())
    assert patch.changes
    baseline = {k: v.tree for k, v in renderer.render(snap).items()}
    patched = {k: v.tree for k, v in renderer.render(snap, patch).items()}
    result = check_preservation(baseline, patched)
    assert result.passed, result.reasons
    body = next(n for n in patched["desktop"].nodes if n.tag == "body")
    assert body.styles["background-color"] == "rgb(246, 243, 238)"
    assert patched["mobile"].nodes[0].tag == "html"
    # 패치를 빼면 원본으로 돌아온다 (FR-20)
    assert style_diff(baseline["desktop"], renderer.render(snap)["desktop"].tree) == {}


INLINE_PAGE = """<html><head><style>
  body { margin: 0; background: #faf7f2; color: #222222; font-family: Georgia, serif; }
  .btn { display: inline-block; padding: 12px 20px; background: #6d28d9; color: #ffffff; border-radius: 8px; }
  .card { width: 300px; padding: 16px; background: #ffffff; border: 1px solid #dddddd; }
</style></head><body>
  <a class="btn" href="#a">클래스 버튼</a>
  <a class="btn" href="#b" style="background: #6d28d9; padding: 14px">인라인 버튼</a>
  <a class="btn" href="#c" style="background-color: #6d28d9 !important">중요 인라인</a>
  <div class="card" style="border: 1px solid #dddddd"><h2>카드</h2><p style="color: #222222">본문</p></div>
  <div class="card"><h2>카드 2</h2><p>본문 2</p></div>
</body></html>"""


def test_inline_styles_are_replaced_by_value(renderer):
    """인라인 style은 스타일시트로 덮을 수 없어 그 속성값만 바꾼다 (14.9절). 다른 인라인 값은 그대로."""
    tree = renderer.render_html(INLINE_PAGE, None, DESKTOP).tree
    ts = bind_tokens(tree)
    patch = build_patch(
        tree, ts, _variant({R.PRIMARY: "#1f6f5c", R.BORDER: "#c9c2b4", R.TEXT: "#2b2b40"}), Locks()
    )
    assert "!important" not in patch.css
    by_sel = {(e.selector, e.property): e for e in patch.inline}
    inline_btn = _node(tree, "인라인 버튼").selector
    assert by_sel[(inline_btn, "background-color")].value == "#1f6f5c"
    assert by_sel[(_node(tree, "중요 인라인").selector, "background-color")].important
    assert (_node(tree, "클래스 버튼").selector, "background-color") not in by_sel  # 스타일시트로 충분
    assert (_node(tree, "본문").selector, "color") in by_sel

    after = renderer.render_html(INLINE_PAGE, None, DESKTOP, patch.css, patch.inline).tree
    for text in ("클래스 버튼", "인라인 버튼", "중요 인라인"):
        assert _node(after, text).styles["background-color"] == "rgb(31, 111, 92)", text
    assert _node(after, "인라인 버튼").styles["padding-top"] == "14px"  # 다른 인라인 값은 그대로
    card = _node(after, "카드")
    card = next(n for n in after.nodes if n.id == card.parent)
    assert {card.styles[f"border-{s}-color"] for s in ("top", "right", "bottom", "left")} == {
        "rgb(201, 194, 180)"
    }
    assert _node(after, "본문").styles["color"] == "rgb(43, 43, 64)"
    # 패치가 모든 변경을 실제로 적용했다
    for c in patch.changes:
        n = after.by_selector(c.selector)
        assert n.styles[c.property] != tree.by_selector(c.selector).styles[c.property], c


def test_dark_site_keeps_surface_separate(renderer):
    """카드 면색이 배경과 아주 가까운 어두운 사이트도 면색을 따로 묶어 배경만 바꿀 수 있다."""
    html = """<html><head><style>
      body { margin: 0; background: #0b0b12; color: #e5e7eb; font-family: Arial, sans-serif; }
      .card { width: 300px; padding: 24px; background: #13131f; border-radius: 16px; }
    </style></head><body><h1>제목</h1>
      <div class="card"><h3>하나</h3><p>설명</p></div><div class="card"><h3>둘</h3><p>설명</p></div>
    </body></html>"""
    tree = renderer.render_html(html, None, DESKTOP).tree
    ts = bind_tokens(tree)
    assert ts.tokens[R.BACKGROUND].value == "#0b0b12" and ts.tokens[R.SURFACE].value == "#13131f"
    patch = build_patch(tree, ts, _variant({R.BACKGROUND: "#1a1714"}), Locks())
    after = renderer.render_html(html, None, DESKTOP, patch.css).tree
    assert next(n for n in after.nodes if n.tag == "body").styles["background-color"] == "rgb(26, 23, 20)"
    card = next(n for n in after.nodes if "card" in n.attrs.get("class", "").split())
    assert card.styles["background-color"] == "rgb(19, 19, 31)"


def test_buttons_keep_hover_and_focus_feedback(_browser, renderer):
    """패치가 원본 :hover보다 우선하므로, 배경을 바꾼 버튼에는 새 색 기준의 상태 색을 넣는다."""
    from worker.tokens.patch import hover_color
    from worker.utils.color import to_hex

    tree = _render(renderer)
    patch = build_patch(tree, bind_tokens(tree), _variant({R.PRIMARY: "#1f6f5c"}), Locks())
    page = _browser.new_page()
    try:
        page.set_content(PAGE.replace("</body>", f"<style>{patch.css}</style></body>"))
        btn = page.locator("a.btn")
        bg = lambda: to_hex(btn.evaluate("e => getComputedStyle(e).backgroundColor"))  # noqa: E731
        assert bg() == "#1f6f5c"
        btn.hover()
        assert bg() == hover_color("#1f6f5c") != "#1f6f5c"
        page.mouse.move(0, 0)
        page.keyboard.press("Tab")  # 키보드 포커스도 같은 상태 색
        assert bg() == hover_color("#1f6f5c")
    finally:
        page.close()
    assert hover_color("#1b1b1b") != "#1b1b1b"  # 어두운 색은 밝게


def test_pool_fonts_are_imported_with_available_weights(renderer):
    """풀 글꼴은 패치 맨 앞에서 불러온다 (안 불러오면 기본 글꼴로 대체됨). 있는 굵기만, 글꼴마다 따로."""
    tree = _render(renderer)
    variant = _variant({R.FONT_HEADING: "Gowun Batang, serif", R.FONT_BODY: "Song Myung, serif"})
    css = build_patch(tree, bind_tokens(tree), variant, Locks()).css
    lines = css.splitlines()
    assert lines[0] == (
        '@import url("https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@400;700&display=swap");'
    )
    assert lines[1].endswith('family=Song+Myung:wght@400&display=swap");')  # 400만 있는 글꼴
    assert not any(line.startswith("@import") for line in lines[2:])
    # 풀에 없는 글꼴(원본 유지 등)은 불러오지 않는다
    other = build_patch(
        tree, bind_tokens(tree), _variant({R.FONT_BODY: "Pretendard, sans-serif"}), Locks()
    ).css
    assert "@import" not in other
