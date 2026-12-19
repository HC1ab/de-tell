"""S07 제목의 한 단어만 이탤릭·색 강조 → 강조 스타일을 풀어 부모 제목과 같게 (8절).

검사기와 같은 기준(signals/s07)으로 다른 스타일을 가진 짧은 인라인 자식을 찾아, 다른 속성만 부모 값을 물려받게
되돌린다 (inherit). 글자 그라데이션 강조면 배경 그림을 지우고 글자 채움을 글자색으로 돌린다.
위계는 제목 자체의 굵기·크기 대비로 이미 드러나므로 새 굵기를 더하지 않는다 (800~900 굵기는 후보 신호 C03).
"""

from __future__ import annotations

from worker.rules.base import Decl, RuleContext, RuleOutput, rule
from worker.signals.s07_one_word_emphasis import _INLINE, _differs, _gradient_text, _len

_RESET = {
    "기울임": ("font-style",),
    "색": ("color", "-webkit-text-fill-color"),
    "글꼴": ("font-family",),
}


@rule("S07")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    allowed = set(ctx.params["reset"])
    ratio_max = ctx.signal_params["span_text_ratio_max"]
    for h in ctx.evidence():
        total = _len(ctx.check.text(h))
        for c in ctx.check.descendants(h):
            if c.tag not in _INLINE:
                continue
            n = _len(ctx.check.text(c))
            diff = _differs(c, h)
            if not (n and diff and n < total * ratio_max):
                continue
            props = [p for kind in diff for p in _RESET[kind]]
            if _gradient_text(c):
                props.append("background-image")
            for prop in props:
                if prop not in allowed:
                    continue
                # 글자 채움은 부모가 글자 그라데이션일 수도 있어 물려받지 않고 글자색으로 돌린다
                value = "currentcolor" if prop == "-webkit-text-fill-color" else "inherit"
                out.decls.append(Decl(c.selector, prop, value, before=c.styles.get(prop, "")))
    return out
