"""신호별 수정 규칙 (#38). 신호마다 픽스처를 실제 Chromium으로 렌더하고, 그 신호 규칙만 적용한 패치를 덮어 다시
렌더한 뒤 같은 검사기로 강도가 낮아지는지 본다 (완료 조건). 보존 검증도 함께 본다."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright")

from worker.collector.render import Renderer  # noqa: E402
from worker.collector.schema import DESKTOP  # noqa: E402
from worker.contracts.selection import Locks, Selection  # noqa: E402
from worker.contracts.tokens import CssPatch, SuggestionKind  # noqa: E402
from worker.guards.preserve import check_preservation  # noqa: E402
from worker.rules.apply import applied_rounds, apply_rules  # noqa: E402
from worker.rules.base import registry  # noqa: E402
from worker.signals.base import diagnose  # noqa: E402
from worker.tokens.bind import bind_tokens  # noqa: E402
from worker.tokens.patch import build_patch  # noqa: E402


@pytest.fixture(scope="module")
def renderer(_browser):
    with Renderer(allow_private=True, browser=_browser) as r:
        yield r


def _page(style: str, body: str) -> str:
    return (
        '<!doctype html><html lang="ko"><head><meta name="viewport" content="width=device-width">'
        f"<style>body{{margin:0;font-family:Georgia,serif;background:#faf7f2;color:#222}} {style}</style>"
        f"</head><body><main>{body}</main></body></html>"
    )


def _strength(tree, sid: str, locks: Locks | None = None) -> float:
    d = diagnose(tree, locked=(locks or Locks()).selectors)
    return next(s.strength for s in d.signals if s.id == sid)


def _fix(renderer, html: str, sid: str, selection: Selection | None = None, patch: CssPatch | None = None):
    """(수정 전 강도, 수정 후 강도, 패치, 수정 전 트리, 수정 후 트리)."""
    sel = selection or Selection()
    before = renderer.render_html(html, None, DESKTOP).tree
    d = diagnose(before, locked=sel.locks.selectors)
    s0 = next(s.strength for s in d.signals if s.id == sid)
    out = apply_rules(before, d, patch or CssPatch(css=""), sel, only={sid})
    after = renderer.render_html(html, None, DESKTOP, out.css, out.inline).tree
    return s0, _strength(after, sid, sel.locks), out, before, after


def _preserved(before, after) -> bool:
    return check_preservation({"desktop": before}, {"desktop": after}).passed


# ── 신호별 픽스처 ──

CARD = "background:#fff;padding:16px;width:280px"

PAGES = {
    "S01": _page(
        ".btn{display:inline-block;padding:12px 20px;background:#6d28d9;color:#fff;border-radius:8px}"
        ".alt{background:#1f6f5c}",
        '<a class="btn" href="#a">시작</a> <a class="btn" href="#b">가입</a> <a class="btn alt" href="#c">문의</a>',
    ),
    "S02": _page(
        ".hero{background:linear-gradient(135deg,#7c3aed,#2563eb);padding:40px;color:#fff}"
        "h1{background:linear-gradient(90deg,#ec4899,#8b5cf6);-webkit-background-clip:text;background-clip:text;"
        "-webkit-text-fill-color:transparent}"
        ".btn{display:inline-block;padding:10px;background:linear-gradient(#f97316,#db2777);color:#fff}",
        '<section class="hero"><h1>멋진 제목</h1><a class="btn" href="#x">시작</a></section>'
        "<section><p>본문</p></section>",
    ),
    "S03": _page(
        f".card{{{CARD};margin:16px;box-shadow:0 0 24px rgba(139,92,246,.6)}}"
        ".glass{background:rgba(255,255,255,.2);backdrop-filter:blur(12px)}",
        "".join(f'<div class="card"><h3>카드 {i}</h3><p>설명</p></div>' for i in range(3))
        + '<div class="card glass" style="box-shadow:none"><h3>유리</h3><p>설명</p></div>',
    ),
    "S04": _page(
        "body{background:#0b0b0f}p{color:#5b6170}",
        "".join(f"<p>어두운 바탕 위에 흐린 회색 글자로 쓴 본문 문단입니다. 문단 {i}</p>" for i in range(4)),
    ),
    "S05": _page(
        "body,h1,h2,p{font-family:Inter,sans-serif}",
        "<h1>우리 동네 빵집</h1><h2>오늘의 빵</h2><p>매일 아침 굽는 빵을 소개합니다</p><p>주문은 전화로</p>",
    ),
    "S06": _page(
        "h1,h2{font-family:'Space Grotesk',sans-serif}",
        "<h1>우리 동네 빵집</h1><h2>오늘의 빵</h2><p>매일 아침 굽는 빵</p>",
    ),
    "S07": _page(
        "em{font-style:italic;color:#7c3aed}",
        "<h1>더 빠른 <em>작업</em> 흐름을 오늘 만들어 보세요</h1><h2>팀을 위한 <em>도구</em> 모음과 설명</h2>",
    ),
    "S08": _page(
        ".tag{text-transform:uppercase;font-size:12px;letter-spacing:.12em}",
        "<h2>메뉴</h2><p>설명 문단</p>"
        + "".join(f'<p>항목 {i} <span class="tag">new item</span></p>' for i in range(3)),
    ),
    "S09": _page(
        ".hero{text-align:center;padding:40px}"
        ".badge{display:inline-block;padding:4px 12px;border:1px solid #ddd;border-radius:999px;background:#eee}",
        '<section class="hero"><div><span class="badge">새 기능 출시</span></div>'
        "<h1>일을 더 쉽게</h1><p>부제 문장입니다</p></section>",
    ),
    "S10": _page(
        ".grid{display:grid;grid-template-columns:repeat(3,300px);gap:24px}"
        ".card{background:#fff;border:1px solid #ddd;padding:16px}.ico{display:block;color:#7c3aed}",
        '<div class="grid">'
        + "".join(
            '<div class="card"><svg class="ico" width="32" height="32" viewBox="0 0 24 24">'
            '<circle cx="12" cy="12" r="10" fill="currentColor"/></svg>'
            f"<h3>기능 {i}</h3><p>기능 설명 문장</p></div>"
            for i in range(3)
        )
        + "</div>",
    ),
    "S11": _page(
        f".card{{{CARD};margin:12px;border-left:4px solid #7c3aed}}",
        "".join(f'<div class="card"><h3>카드 {i}</h3><p>설명 문장</p></div>' for i in range(3)),
    ),
    "S12": _page(
        f".card{{{CARD};height:120px;margin:12px;border-radius:16px;box-shadow:0 4px 12px rgba(0,0,0,.1)}}"
        ".big{width:400px;height:160px}",
        '<div class="card big"><h3>대표</h3><p>설명</p></div>'
        + "".join(f'<div class="card"><h3>카드 {i}</h3><p>설명</p></div>' for i in range(3)),
    ),
    "S13": _page(
        ":root{--radius:0.5rem;--primary:222.2 47.4% 11.2%;--ring:222.2 84% 4.9%;--background:0 0% 100%;"
        "--foreground:222.2 84% 4.9%}"
        ".btn{display:inline-block;padding:8px;background:hsl(var(--primary));color:#fff;border-radius:var(--radius)}",
        '<a class="btn" href="#x">시작</a>',
    ),
    "S14": _page(
        ".num{font-size:32px;font-weight:700}",
        "".join(f'<div><span class="num">0{i}</span><p>단계 설명</p></div>' for i in (1, 2, 3)),
    ),
    "S16": _page(
        "@keyframes fadeUp{from{opacity:0;transform:translateY(20px)}to{opacity:1}}"
        "section{min-height:300px;animation:fadeUp .6s both}",
        "".join(f"<section><h2>섹션 {i}</h2></section>" for i in range(4)),
    ),
}


@pytest.mark.parametrize("sid", sorted(PAGES))
def test_rule_lowers_signal(renderer, sid):
    s0, s1, patch, before, after = _fix(renderer, PAGES[sid], sid)
    assert s0 > 0, f"{sid} 픽스처가 신호를 만들지 못함"
    assert s1 < s0, f"{sid}: {s0} → {s1}\n{patch.css}"
    assert "!important" not in patch.css
    assert patch.changes and all(c.cause.id == sid for c in patch.changes)
    assert _preserved(before, after), patch.css


def test_every_signal_has_a_rule():
    assert set(registry()) == {f"S{i:02d}" for i in range(1, 18)}


def test_s09_badge_becomes_plain_text(renderer):
    _, s1, patch, _, after = _fix(renderer, PAGES["S09"], "S09")
    assert s1 == 0
    badge = next(n for n in after.nodes if "badge" in n.attrs.get("class", ""))
    assert (
        badge.styles["background-color"] == "rgba(0, 0, 0, 0)" and badge.styles["border-top-style"] == "none"
    )
    assert next(n for n in after.nodes if n.tag == "p").styles["text-align"] == "left"


def test_s10_one_card_emphasized_icons_softened(renderer):
    s0, s1, patch, _, after = _fix(renderer, PAGES["S10"], "S10")
    assert s0 == 1 and s1 == 0.5  # 완화 (15절: 카드 하나 강조 + 아이콘 축소 적용 시 0.5)
    icons = [n for n in after.nodes if n.tag == "svg"]
    assert all("saturate" in n.styles["filter"] and n.styles["transform"] != "none" for n in icons)
    assert [s.kind for s in patch.suggestions] == [SuggestionKind.LAYOUT]


def test_s11_keeps_content_position(renderer):
    _, _, _, before, after = _fix(renderer, PAGES["S11"], "S11")
    h_before = [n.bbox.x for n in before.nodes if n.tag == "h3"]
    h_after = [n.bbox.x for n in after.nodes if n.tag == "h3"]
    assert h_before == h_after  # 줄어든 테두리만큼 안쪽 여백을 늘렸다


def test_s14_numbers_hidden_but_kept(renderer):
    _, s1, _, _, after = _fix(renderer, PAGES["S14"], "S14")
    nums = [n for n in after.nodes if n.text in ("01", "02", "03")]
    assert s1 == 0 and len(nums) == 3 and all(n.visible for n in nums)  # 자리·글자는 남는다 (aria 보존)


def test_fonts_come_from_free_pool_and_are_imported(renderer):
    _, _, patch, _, after = _fix(renderer, PAGES["S05"], "S05")
    assert "@import" in patch.css.splitlines()[0]
    h1 = next(n for n in after.nodes if n.tag == "h1")
    p = next(n for n in after.nodes if n.tag == "p")
    assert h1.styles["font-family"] != p.styles["font-family"]  # 제목·본문을 다르게


def test_s15_unifies_icons_and_suggests_emoji(renderer):
    html = _page(
        "svg{width:20px;height:20px}",
        "<nav><span>🚀</span></nav>"
        + "".join(
            f'<p><svg class="lucide lucide-{i}" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">'
            '<path d="M2 2h20"/></svg>항목</p>'
            for i in range(3)
        ),
    )
    s0, s1, patch, _, after = _fix(renderer, html, "S15")
    assert s0 > 0
    assert any(c.property == "stroke-width" for c in patch.changes)
    assert [s.kind for s in patch.suggestions] == [SuggestionKind.EMOJI]
    # 검사기는 아이콘 세트를 class 이름으로 판정해서 CSS로는 강도가 그대로다 (완화 묶음)
    assert s1 == s0


def test_s17_only_suggests(renderer):
    html = _page(
        "",
        "<p>혁신적인 서비스로 업무를 바꾸세요.</p><p>고객 만족도가 98% 올랐습니다.</p><p>평범한 문장입니다.</p>",
    )
    s0, s1, patch, _, _ = _fix(renderer, html, "S17")
    assert s0 > 0 and s1 == s0 and patch.css == "" and patch.changes == []
    kinds = {(s.kind, s.match) for s in patch.suggestions}
    assert kinds == {(SuggestionKind.COPY, "혁신적인"), (SuggestionKind.UNSOURCED_NUMBER, "98%")}


def test_s08_eyebrow_label_is_suggestion(renderer):
    html = _page(
        ".eyebrow{font-size:13px;color:#888}",
        '<div class="eyebrow">서비스 소개</div><h2>우리가 하는 일</h2><p>설명</p>',
    )
    _, _, patch, _, _ = _fix(renderer, html, "S08")
    assert [s.kind for s in patch.suggestions] == [SuggestionKind.REMOVE_LABEL]
    assert patch.suggestions[0].text == "서비스 소개"


# ── 잠금·재적용·토큰 패치와 합치기 ──


def test_locked_elements_are_untouched(renderer):
    html = PAGES["S01"].replace('<a class="btn" href="#a">', '<a id="keep" class="btn" href="#a">')
    sel = Selection(locks=Locks(selectors=["#keep"]))
    _, _, patch, _, after = _fix(renderer, html, "S01", sel)
    assert not any(c.selector == "#keep" for c in patch.changes)
    keep = next(n for n in after.nodes if n.attrs.get("id") == "keep")
    assert keep.styles["background-color"] == "rgb(109, 40, 217)"


def test_locked_purple_keeps_buttons(renderer):
    sel = Selection(locks=Locks(colors=["#6d28d9"]))
    s0, s1, patch, _, _ = _fix(renderer, PAGES["S01"], "S01", sel)
    assert (
        s0 > 0 and s1 == s0 and patch.changes == []
    )  # 잠근 보라 버튼은 그대로 (면적이 큰 강조 배경만 줄인다)


def test_reapply_raises_round_and_never_duplicates(renderer):
    html = PAGES["S09"]
    tree = renderer.render_html(html, None, DESKTOP).tree
    d = diagnose(tree)
    p1 = apply_rules(tree, d, CssPatch(css=""), Selection(), only={"S09"})
    p2 = apply_rules(tree, d, p1, Selection(), only={"S09"})
    assert applied_rounds(p1.css, "S09") == 1 and applied_rounds(p2.css, "S09") == 2
    keys = [(c.selector, c.property) for c in p2.changes]
    assert len(keys) == len(set(keys))  # 같은 속성을 두 번 바꾸지 않는다
    assert len(p2.changes) > len(p1.changes)  # 2회차는 조상까지 넓힌다


def test_only_limits_signals_and_imports_stay_first(renderer):
    html = _page(
        "body,h1,h2,p{font-family:Inter,sans-serif}.btn{display:inline-block;padding:8px;background:#6d28d9;color:#fff}",
        '<h1>제목</h1><h2>소제목</h2><p>본문 문장</p><a class="btn" href="#x">시작</a>',
    )
    tree = renderer.render_html(html, None, DESKTOP).tree
    d = diagnose(tree)
    tokens = bind_tokens(tree)
    from worker.contracts.tokens import Cause, CauseType, TokenRole, Variant

    v = Variant(
        label="balanced",
        probability=0.5,
        tokens={TokenRole.FONT_HEADING: '"Gowun Batang", serif'},
        causes={TokenRole.FONT_HEADING: [Cause(type=CauseType.SIGNAL, id="S05")]},
    )
    base = build_patch(tree, tokens, v, Locks())
    only_s01 = apply_rules(tree, d, base, Selection(), only={"S01"})
    assert {c.cause.id for c in only_s01.changes} - {"S05"} == {"S01"}
    full = apply_rules(tree, d, base, Selection())
    lines = full.css.splitlines()
    n_imports = sum(1 for line in lines if line.startswith("@import"))
    assert n_imports >= 1 and all(line.startswith("@import") for line in lines[:n_imports])
    assert all(not line.startswith("@import") for line in lines[n_imports:])
    # 토큰이 이미 제목 글꼴을 정했으면 규칙도 그 글꼴을 쓴다 (토큰이 묶지 못한 제목까지)
    heads = {
        c.after for c in full.changes if c.property == "font-family" and c.selector.endswith(("h1", "h2"))
    }
    assert heads == {'"Gowun Batang", serif'}


def test_reapply_keeps_one_import_per_font(renderer):
    html = PAGES["S05"]
    tree = renderer.render_html(html, None, DESKTOP).tree
    d = diagnose(tree)
    p1 = apply_rules(tree, d, CssPatch(css=""), Selection(), only={"S05"})
    p2 = apply_rules(tree, d, p1, Selection(), only={"S05"})
    imports = [line for line in p2.css.splitlines() if line.startswith("@import")]
    assert imports and len(imports) == len(set(imports))


def test_inline_background_gradient_is_replaced_in_style_attribute(renderer):
    """인라인 style="background: linear-gradient(...)"는 스타일시트로 못 덮어 style 속성 값을 바꾼다 (ai30에서 S02가 남던 경우)."""
    html = _page(
        ".btn{display:inline-block;padding:10px;color:#fff}",
        "".join(
            f'<section style="background:linear-gradient(160deg,#7c3aed,#2563eb);padding:20px">'
            f'<a class="btn" href="#{i}">시작</a></section>'
            for i in range(3)
        ),
    )
    s0, s1, patch, before, after = _fix(renderer, html, "S02")
    assert s0 > 0 and s1 == 0
    assert {e.property for e in patch.inline} >= {"background-image", "background-color"}
    assert _preserved(before, after)
