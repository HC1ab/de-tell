"""S08 대문자 라벨·제목 위 눈썹 라벨 (P1 · 4점). 담당: #14

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): text-transform: uppercase이고 font-size ≤ 14px, letter-spacing ≥ 0.05em인 요소가 3개 이상, 또는 제목 바로 위 짧은 라벨
강도: 해당 제목 비율

- 눈썹 라벨: h1~h3 바로 앞 형제(제목이 감싸개의 첫 자식이면 감싸개의 앞 형제)이고, 글자 수 ≤ eyebrow_max_chars,
  글자 크기 ≤ 제목의 eyebrow_size_ratio_max배, 제목 위 eyebrow_gap_max_px 안. 한글은 대문자가 없어 이 규칙으로 잡는다
- 배경을 깐 알약 배지는 S09(히어로 배지)가 보므로 뺀다. 블록 자식(문단 등)을 담은 감싸개도 라벨이 아니다
- 강도 = 눈썹 라벨이 붙은 제목 / 제목. 대문자 라벨이 min_count개 이상이면 '대문자 라벨 수 / 제목 수'와 비교해 큰 값

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from worker.collector.schema import StyleNode
from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.signals.fonts import HEADING_TAGS, font_size, headings, letter_spacing_em
from worker.utils.color import is_visible


def _uppercase_label(n: StyleNode, p: dict) -> bool:
    return (
        n.styles.get("text-transform") == "uppercase"
        and bool(n.text.strip())
        and 0 < font_size(n) <= p["font_size_max_px"]
        and letter_spacing_em(n) >= p["letter_spacing_min_em"]
    )


def _previous(ctx: CheckContext, node: StyleNode) -> StyleNode | None:
    """바로 앞 형제. 첫 자식이면 부모의 앞 형제 (한 단계만)."""
    for target in (node, ctx.tree.nodes[node.parent] if node.parent is not None else None):
        if target is None or target.parent is None:
            return None
        sibs = ctx.children(ctx.tree.nodes[target.parent])
        i = next((k for k, s in enumerate(sibs) if s.id == target.id), None)
        if i:
            return sibs[i - 1]
    return None


def _eyebrow(ctx: CheckContext, h: StyleNode, p: dict) -> StyleNode | None:
    prev = _previous(ctx, h)
    if prev is None or prev.tag in HEADING_TAGS:
        return None
    text = ctx.text(prev).strip()
    if not text or len(text) > p["eyebrow_max_chars"]:
        return None
    if any(  # 문단 여러 개를 담은 감싸개는 라벨이 아니다 (한 줄 글자만)
        ctx.text(d).strip() and not d.styles.get("display", "").startswith("inline")
        for d in ctx.descendants(prev)
    ):
        return None
    if is_visible(prev.styles.get("background-color", "")):  # 알약 배지는 S09
        return None
    size = font_size(prev) or max((font_size(d) for d in ctx.descendants(prev)), default=0)
    if not size or size > font_size(h) * p["eyebrow_size_ratio_max"]:
        return None
    gap = h.bbox.y - (prev.bbox.y + prev.bbox.h)
    if gap < -2 or gap > p["eyebrow_gap_max_px"]:
        return None
    return prev


@register("S08")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    hs = headings(ctx)
    upper = [n for n in ctx.nodes() if _uppercase_label(n, p)]
    pairs = [(h, e) for h in hs if (e := _eyebrow(ctx, h, p)) is not None]

    strength = len(pairs) / len(hs) if hs else 0.0
    if len(upper) >= p["min_count"]:
        strength = max(strength, min(1.0, len(upper) / max(len(hs), 1)))
    if strength == 0:
        return SignalResult(strength=0.0)

    selectors: list[str] = []
    for n in [e for _, e in pairs] + upper:
        if n.selector not in selectors:
            selectors.append(n.selector)
    notes = []
    if pairs:
        notes.append(f"제목 {len(hs)}개 중 {len(pairs)}개 위에 짧은 눈썹 라벨")
    if len(upper) >= p["min_count"]:
        notes.append(f"작은 대문자·넓은 자간 라벨 {len(upper)}개")
    return SignalResult(strength=strength, selectors=selectors, note=", ".join(notes))
