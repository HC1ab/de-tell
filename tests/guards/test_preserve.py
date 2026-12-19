import pytest

from worker.guards.preserve import check_preservation, find_sections

PAGE = """
<header id="top" style="padding:16px 40px;display:flex;justify-content:space-between">
  <strong>가게 이름</strong><a href="/menu">메뉴</a>
</header>
<main>
  <section id="hero" style="padding:80px 40px;text-align:center">
    <h1>매일 굽는 빵</h1><p>동네에서 가장 오래된 빵집입니다.</p>
    <a href="/order" style="display:inline-block;padding:12px 24px;background:#6366f1;color:#fff">주문하기</a>
  </section>
  <section id="menu" style="padding:60px 40px;display:grid;grid-template-columns:repeat(3,1fr);gap:24px">
    <div><img src="/a.jpg" alt="식빵" width="200" height="120"><h3>식빵</h3><p>3,000원</p></div>
    <div><img src="/b.jpg" alt="바게트" width="200" height="120"><h3>바게트</h3><p>4,000원</p></div>
    <div><img src="/c.jpg" alt="크루아상" width="200" height="120"><h3>크루아상</h3><p>3,500원</p></div>
  </section>
  <section id="visit" style="padding:60px 40px"><h2>오시는 길</h2><p>서울시 어딘가 12</p></section>
</main>
<footer style="padding:24px 40px"><p>© 빵집</p></footer>
"""


@pytest.fixture
def trees(tree_from_html):
    def make(patch: str = "", html: str = PAGE) -> dict:
        page = html + (f"<style>{patch}</style>" if patch else "")
        return {"desktop": tree_from_html(page), "mobile": tree_from_html(page, mobile=True)}

    return make


def test_sections_skip_wrappers_and_split_main(trees):
    secs = find_sections(trees()["desktop"])
    assert [s.attrs.get("id") or s.tag for s in secs] == ["top", "hero", "menu", "visit", "footer"]


def test_sections_ignore_offscreen_helpers_and_small_badges(tree_from_html):
    """Gamma의 화면 밖 글자 측정용 요소, 떠 있는 작은 배지가 감싸개 건너뛰기를 막지 않는다."""
    html = """<style>body{margin:0} section{height:600px} pre{margin:0}</style>
    <pre id="m1" style="position:absolute;top:-500px;width:10px;height:10px"></pre>
    <pre id="m2" style="position:absolute;top:-500px;width:10px;height:10px"></pre>
    <div id="__next"><div id="app">
      <header id="top" style="height:80px">가게</header>
      <section id="a">첫 섹션</section><section id="b">둘째 섹션</section>
      <footer id="f" style="height:120px">끝</footer>
    </div></div>
    <aside id="badge" style="position:fixed;right:8px;bottom:8px;width:140px;height:24px">배지</aside>"""
    for mobile in (False, True):
        secs = find_sections(tree_from_html(html, mobile=mobile))
        assert [s.attrs.get("id") for s in secs] == ["top", "a", "b", "f"]


def test_color_and_font_weight_patch_passes(trees):
    patch = "#hero a{background:#1f6f5c!important} h1,h2,h3{color:#2b2118} body{background:#fbf7f0}"
    r = check_preservation(trees(), trees(patch))
    assert r.passed, r.reasons
    assert all(s["iou"] == 1.0 for s in r.details["desktop"]["sections"])
    assert r.details["mobile"]["height_change"] == 0


def test_large_padding_change_fails_section_iou(trees):
    r = check_preservation(trees(), trees("#menu{padding:160px 200px!important}"))
    assert not r.passed
    assert any("menu" in reason and "겹침률" in reason for reason in r.reasons)
    menu = next(
        s
        for s in r.details["desktop"]["sections"]
        if s["section"].endswith("#menu") or "menu" in s["section"]
    )
    assert menu["iou"] < 0.85


def test_page_height_change_fails(trees):
    r = check_preservation(trees(), trees("p{font-size:40px;line-height:1.6}"))
    assert not r.passed
    assert any("페이지 높이" in reason for reason in r.reasons)


def test_hidden_section_fails(trees):
    r = check_preservation(trees(), trees("#visit{display:none}"))
    assert not r.passed
    assert r.details["desktop"]["hidden_text"]


def test_dom_or_content_change_fails(trees):
    changed = PAGE.replace("매일 굽는 빵", "매일 굽는 케이크")
    r = check_preservation(trees(), trees(html=changed))
    assert not r.passed and any("텍스트" in reason for reason in r.reasons)

    relinked = PAGE.replace('href="/order"', 'href="/buy"')
    assert not check_preservation(trees(), trees(html=relinked)).passed

    extra = PAGE.replace("<p>3,000원</p>", "<p>3,000원</p><span>신제품</span>")
    r = check_preservation(trees(), trees(html=extra))
    assert not r.passed and r.details["desktop"].get("dom_changed")


def test_missing_viewport_fails(trees):
    t = trees()
    r = check_preservation(t, {"desktop": t["desktop"]})
    assert not r.passed and "mobile" in r.reasons[0]
