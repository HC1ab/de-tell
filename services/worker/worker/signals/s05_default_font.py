"""S05 기본 글꼴만 사용 (P0 · 10점). 담당: #14

판정 (14.5절 초기값, 임계값은 ctx.params = config/signals.yaml): h1~h3와 본문의 첫 font-family가 기본 글꼴 목록에 있음. 한글 목록은 #23 결과로 결정
강도: 제목 1·본문 1 중 해당 비율

- 제목 글꼴: h1~h3에서 가장 많이 쓴 첫 글꼴. 제목이 없으면 본문만 본다 (강도는 0 또는 1)
- 본문 글꼴: p·li 등 본문 요소에서 가장 많이 쓴 첫 글꼴 (없으면 body)
- 목록 = default_fonts + default_stack_fonts + korean_default_fonts. Tailwind 기본 스택(ui-sans-serif, system-ui …)과
  글꼴을 지정하지 않은 브라우저 기본값도 '기본 글꼴'로 본다
- 'Inter Variable'처럼 변형 이름도 같은 글꼴로 본다

양성·음성 HTML 픽스처 테스트를 tests/signals/에 함께 둔다.
"""

from collections import Counter

from worker.contracts.diagnosis import SignalResult
from worker.signals.base import CheckContext, register
from worker.signals.fonts import body_font, font_of, headings, in_list


@register("S05")
def check(ctx: CheckContext) -> SignalResult:
    p = ctx.params
    defaults = [
        *p["default_fonts"],
        *p.get("default_stack_fonts", []),
        *(p.get("korean_default_fonts") or []),
    ]

    parts: list[tuple[str, str, list]] = []  # (부분, 글꼴, 그 글꼴을 쓴 요소)
    hs = headings(ctx)
    if hs:
        font = Counter(font_of(h) for h in hs).most_common(1)[0][0]
        parts.append(("제목", font, [h for h in hs if font_of(h) == font]))
    font, nodes = body_font(ctx)
    if nodes:
        parts.append(("본문", font, nodes))
    if not parts:
        return SignalResult(strength=0.0)

    hits = [(name, font, nodes) for name, font, nodes in parts if in_list(font or "serif", defaults)]
    if not hits:
        return SignalResult(strength=0.0)
    selectors: list[str] = []
    for _, _, nodes in hits:
        selectors += [n.selector for n in nodes[:5] if n.selector not in selectors]
    note = ", ".join(f"{name} {font or '브라우저 기본'}" for name, font, _ in hits) + " (기본 글꼴)"
    return SignalResult(strength=len(hits) / len(parts), selectors=selectors, note=note)
