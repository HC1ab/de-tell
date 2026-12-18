"""수정 강도 약·중·강 (#54, FR-11): 변경 항목 수가 약 < 중 < 강이고, 강도마다 보존 가드를 통과한다."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright")

from worker.collector.render import Renderer  # noqa: E402
from worker.collector.schema import DESKTOP  # noqa: E402
from worker.contracts.selection import Selection, Strength  # noqa: E402
from worker.contracts.tokens import Cause, CauseType, TokenRole, Variant  # noqa: E402
from worker.guards.preserve import check_preservation  # noqa: E402
from worker.rules.apply import apply_rules  # noqa: E402
from worker.rules.strength import STRONG_CAUSE, for_strength  # noqa: E402
from worker.signals.base import diagnose  # noqa: E402
from worker.tokens.bind import bind_tokens  # noqa: E402
from worker.tokens.patch import build_patch  # noqa: E402

R = TokenRole
PAGE = """<!doctype html><html lang="ko"><head><style>
  body { margin: 0; font-family: Inter, sans-serif; background: #fff; color: #111827; }
  .hero { text-align: center; padding: 38px 22px; background: linear-gradient(135deg, #7c3aed, #2563eb); color: #fff; }
  .btn { display: inline-block; padding: 12px 20px; background: #6d28d9; color: #fff; border-radius: 8px; }
  .grid { display: flex; }
  .card { width: 260px; margin: 12px; padding: 18px 14px; background: #fff; border-radius: 16px; text-align: center;
          box-shadow: 0 4px 12px rgba(0, 0, 0, .1); }
  h1, h2, h3 { font-family: Inter, sans-serif; }
</style></head><body><main>
  <section class="hero"><h1>일을 더 쉽게</h1><p>설명 문장입니다</p><a class="btn" href="#a">시작하기</a></section>
  <section class="grid">
    <div class="card"><h3>카드 1</h3><p>설명</p></div><div class="card"><h3>카드 2</h3><p>설명</p></div>
    <div class="card"><h3>카드 3</h3><p>설명</p></div>
  </section>
</main></body></html>"""

VARIANT = Variant(
    label="balanced",
    probability=0.3,
    tokens={R.PRIMARY: "#1f6f5c", R.FONT_HEADING: "Gowun Batang, serif", R.RADIUS_CARD: "4px"},
    causes={r: [Cause(type=CauseType.SIGNAL, id="S01")] for r in (R.PRIMARY, R.FONT_HEADING, R.RADIUS_CARD)},
)


@pytest.fixture(scope="module")
def renderer(_browser):
    with Renderer(allow_private=True, browser=_browser) as r:
        yield r


def _patch(tree, strength: Strength):
    sel = Selection(strength=strength)
    variant = for_strength(VARIANT, strength)
    patch = build_patch(tree, bind_tokens(tree, sel.locks), variant, sel.locks)
    return apply_rules(tree, diagnose(tree), patch, sel)


def test_change_count_grows_with_strength(renderer):
    base = renderer.render_html(PAGE, None, DESKTOP)
    patches = {s: _patch(base.tree, s) for s in Strength}
    n = {s: len(p.changes) for s, p in patches.items()}
    assert n[Strength.LIGHT] < n[Strength.MEDIUM] < n[Strength.STRONG], n

    light = patches[Strength.LIGHT]
    assert all(c.cause.type == CauseType.SIGNAL for c in light.changes)
    assert not any("radius" in c.property for c in light.changes)  # 약: 모서리는 안 바꾼다

    strong = patches[Strength.STRONG]
    extra = [c for c in strong.changes if c.cause.id == STRONG_CAUSE]
    assert extra and all(c.cause.type == CauseType.USER_CHOICE for c in extra)
    assert {c.property for c in extra} >= {"padding-top", "text-align"}
    for c in extra:  # 여백은 ±8px 안에서 격자로
        if c.property.startswith("padding"):
            assert abs(float(c.after[:-2]) - float(c.before[:-2])) <= 8 and float(c.after[:-2]) % 8 == 0

    for s, p in patches.items():
        after = renderer.render_html(PAGE, None, DESKTOP, p.css, p.inline)
        assert check_preservation({"desktop": base.tree}, {"desktop": after.tree}).passed, s


def test_strong_rules_apply_once(renderer):
    tree = renderer.render_html(PAGE, None, DESKTOP).tree
    once = _patch(tree, Strength.STRONG)
    again = apply_rules(tree, diagnose(tree), once, Selection(strength=Strength.STRONG))
    assert again.css.count("detell:rule strength") == 1
