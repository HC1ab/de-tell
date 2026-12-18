"""잠금 처리 확인 (#27). 토큰 패치(#25)와 수정 규칙(#38)을 모두 적용한 3안에서 실제 Chromium으로 본다.

- FR-06: 잠근 색은 3안 모두에서 값이 같다 (그 색을 쓰던 요소가 그대로 그 색)
- FR-07: 잠근 요소(와 하위 요소)의 계산된 스타일이 원본과 같다
"""

from __future__ import annotations

import pytest

pytest.importorskip("playwright")

from worker.collector.render import Renderer  # noqa: E402
from worker.collector.schema import DESKTOP  # noqa: E402
from worker.contracts.selection import Locks, Selection  # noqa: E402
from worker.contracts.tokens import Cause, CauseType, TokenRole, Variant  # noqa: E402
from worker.rules.apply import apply_rules  # noqa: E402
from worker.signals.base import diagnose  # noqa: E402
from worker.tokens.bind import bind_tokens, locked_ids  # noqa: E402
from worker.tokens.patch import build_patch  # noqa: E402

R = TokenRole
PURPLE = "rgb(109, 40, 217)"  # #6d28d9

# AI 티 신호가 여럿 있는 페이지 (보라 버튼 S01, 그라데이션 S02, 기본 글꼴 S05, 가운데 히어로 S09, 카드 키트 S12)
PAGE = """<!doctype html><html lang="ko"><head><style>
  body { margin: 0; font-family: Inter, sans-serif; background: #ffffff; color: #111827; }
  .hero { text-align: center; padding: 40px; background: linear-gradient(135deg, #7c3aed, #2563eb); color: #fff; }
  .badge { display: inline-block; padding: 4px 12px; border-radius: 999px; background: #ede9fe; color: #6d28d9; }
  .btn { display: inline-block; padding: 12px 20px; background: #6d28d9; color: #ffffff; border-radius: 8px; }
  .card { width: 280px; height: 120px; margin: 12px; padding: 16px; background: #fff; border-radius: 16px;
          box-shadow: 0 4px 12px rgba(0, 0, 0, .1); }
  h1, h2, h3 { font-family: Inter, sans-serif; }
</style></head><body><main>
  <section class="hero"><div><span class="badge">새 기능</span></div><h1>일을 더 쉽게</h1>
    <a class="btn" href="#a">시작하기</a></section>
  <section id="brand" class="hero"><h2>우리 브랜드</h2><p>잠근 섹션</p><a class="btn" href="#b">문의</a></section>
  <section>
    <div class="card"><h3>카드 1</h3><p>설명</p></div><div class="card"><h3>카드 2</h3><p>설명</p></div>
    <div class="card"><h3>카드 3</h3><p>설명</p></div><a class="btn" href="#c">더 보기</a>
  </section>
</main></body></html>"""

VARIANTS = [
    {R.PRIMARY: "#1f6f5c", R.FONT_HEADING: "Gowun Batang, serif", R.RADIUS_CARD: "4px"},
    {R.PRIMARY: "#b4532a", R.FONT_HEADING: "Hahmlet, serif", R.RADIUS_CARD: "8px"},
    {R.PRIMARY: "#2b4c7e", R.FONT_HEADING: "IBM Plex Sans KR, sans-serif", R.RADIUS_CARD: "0px"},
]


@pytest.fixture(scope="module")
def renderer(_browser):
    with Renderer(allow_private=True, browser=_browser) as r:
        yield r


def _restyle(renderer, locks: Locks):
    """3안 각각: 토큰 패치 + 모든 규칙 → 렌더한 트리. (원본 트리, [수정 트리])"""
    tree = renderer.render_html(PAGE, None, DESKTOP).tree
    sel = Selection(locks=locks)
    d = diagnose(tree, locked=locks.selectors)
    tokens = bind_tokens(tree, locks)
    out = []
    for values in VARIANTS:
        v = Variant(
            label="balanced",
            probability=0.3,
            tokens=values,
            causes={r: [Cause(type=CauseType.SIGNAL, id="S01")] for r in values},
        )
        patch = apply_rules(tree, d, build_patch(tree, tokens, v, locks), sel)
        out.append(renderer.render_html(PAGE, None, DESKTOP, patch.css, patch.inline).tree)
    return tree, out


def test_locked_element_styles_unchanged_in_all_variants(renderer):
    """FR-07: 잠근 섹션과 그 하위 요소의 계산된 스타일이 3안 모두 원본과 같다 (크기는 글꼴 바뀐 바깥 때문에 제외)."""
    locks = Locks(selectors=["#brand"])
    tree, variants = _restyle(renderer, locks)
    ids = locked_ids(tree, locks.selectors)
    assert len(ids) >= 4
    for after in variants:
        for i in ids:
            o, a = tree.nodes[i], after.nodes[i]
            diff = {k: (v, a.styles.get(k)) for k, v in o.styles.items() if a.styles.get(k) != v}
            diff = {k: v for k, v in diff.items() if k not in ("width", "height")}
            assert not diff, (o.selector, diff)
    # 잠그지 않은 곳은 실제로 바뀌었다 (패치가 비어서 통과한 게 아님)
    hero_btn = next(n for n in variants[0].nodes if n.text == "시작하기")
    assert hero_btn.styles["background-color"] != PURPLE


def test_locked_color_kept_in_all_variants(renderer):
    """FR-06: 잠근 색(보라)은 3안 모두에서 그 색을 쓰던 버튼에 그대로 남는다 (S01 규칙도 잠근 색 버튼은 두고 면적만 줄임)."""
    tree, variants = _restyle(renderer, Locks(colors=["#6d28d9"]))
    buttons = [n.id for n in tree.nodes if n.text in ("시작하기", "문의", "더 보기")]
    assert all(tree.nodes[i].styles["background-color"] == PURPLE for i in buttons)
    for after in variants:
        assert all(after.nodes[i].styles["background-color"] == PURPLE for i in buttons)
    # 다른 안의 차이(글꼴·모서리)는 그대로 적용됐다
    fonts = {next(n for n in a.nodes if n.tag == "h1").styles["font-family"] for a in variants}
    assert len(fonts) == 3
