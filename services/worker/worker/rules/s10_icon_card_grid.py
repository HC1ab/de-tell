"""S10 아이콘 얹은 같은 카드 3~4열 → 배치는 두고 카드 하나만 강조, 아이콘 크기·채도를 낮춤 (7·8절, 완화만).

- 검사기와 같은 기준(signals/s10)으로 아이콘 카드 그룹을 다시 찾는다
- 그룹의 첫 카드(읽는 순서상 가장 앞)를 강조한다: 바탕에 새 주색을 emphasis_tint만큼 섞는다.
  검사기는 '카드 하나만 겉모양이 다름'을 완화로 보고 강도를 mitigated_strength로 낮춘다
- 아이콘은 transform: scale과 filter: saturate로 줄인다 (자리 크기는 그대로라 배치가 흔들리지 않는다).
  이미 transform이 있는 아이콘은 크기를 건드리지 않는다
- 배치를 바꾸면 나아지는 경우는 제안만 남긴다 (FR-25)
"""

from __future__ import annotations

from worker.contracts.tokens import Suggestion, SuggestionKind
from worker.rules.base import Decl, RuleContext, RuleOutput, mix, rule
from worker.signals.s10_icon_card_grid import _ICON_MAX, _ICON_MIN, _candidate, _icon_card, _one_emphasized
from worker.utils.color import is_visible


@rule("S10")
def fix(ctx: RuleContext) -> RuleOutput:
    out = RuleOutput()
    p = ctx.params
    groups = [g for n in ctx.nodes() if (g := _candidate(ctx.check, n, ctx.signal_params))]
    for group in groups:
        if not all(_icon_card(ctx.check, c) for c in group):
            continue
        if not _one_emphasized(group):
            lead = group[0]
            bg = lead.styles.get("background-color", "")
            base = bg if is_visible(bg) else ctx.backdrop(lead)
            out.decls.append(
                Decl(
                    lead.selector, "background-color", mix(base, ctx.primary(), p["emphasis_tint"]), before=bg
                )
            )
        for card in group:
            for d in ctx.check.descendants(card):
                if d.tag not in ("svg", "img") or not (_ICON_MIN <= max(d.bbox.w, d.bbox.h) <= _ICON_MAX):
                    continue
                s = d.styles
                out.decls.append(
                    Decl(d.selector, "filter", f"saturate({p['icon_saturate']})", before=s.get("filter", ""))
                )
                if s.get("transform", "none") == "none":
                    out.decls.append(
                        Decl(d.selector, "transform", f"scale({p['icon_scale']})", before="none")
                    )
        out.suggestions.append(
            Suggestion(
                signal="S10",
                kind=SuggestionKind.LAYOUT,
                selector=group[0].selector,
                message=f"같은 모양 카드 {len(group)}개가 나란히 있습니다. 가장 중요한 항목을 크게 두고 나머지를 목록으로 바꾸면 덜 틀에 박혀 보입니다",
            )
        )
    return out
