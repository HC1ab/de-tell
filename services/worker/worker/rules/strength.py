"""수정 강도 약·중·강 (PRD 7절, FR-11). 담당: #54

| 강도 | 바꾸는 범위 |
| --- | --- |
| 약 | 색·글꼴 토큰만 (for_strength가 안의 다른 토큰을 빼고, apply_rules는 규칙을 쓰지 않는다) |
| 중 (MVP 기본) | + 신호별 규칙: 모서리·그림자·테두리·아이콘, 히어로 텍스트 정렬, 반복 모션 |
| 강 | + 여백 미세 조정(±8px), 카드 안 정렬 (strong_rules). 신호와 짝이 없어 원인은 사용자 선택 'strength' |

강의 두 처리는 배치를 흔들지 않는 범위만 한다
- 여백: 카드·섹션의 안쪽 여백 중 격자(grid_px)에서 벗어난 값을 가장 가까운 격자 값으로 (최대 max_delta_px)
- 카드 안 정렬: 가운데 정렬된 카드 안 글을 왼쪽 정렬로 (상자 위치·크기는 그대로)
"""

from __future__ import annotations

from worker.collector.schema import StyleTree
from worker.contracts.selection import Selection, Strength
from worker.contracts.tokens import Variant
from worker.rules.base import Decl, RuleOutput
from worker.signals.base import CheckContext
from worker.utils.config import load_yaml
from worker.utils.css import px

STRONG_CAUSE = "strength"
STRONG_MARK = "/* detell:rule strength round 1 */"
_SIDES = ("top", "right", "bottom", "left")
_CENTER = ("center", "-webkit-center")


def _cfg() -> dict:
    return load_yaml("rules.yaml")["strength"]


def for_strength(variant: Variant, strength: Strength) -> Variant:
    """강도에 맞게 줄인 안. 약이면 색·글꼴 토큰만 남긴다."""
    if strength != Strength.LIGHT:
        return variant
    groups = tuple(f"{g}." for g in _cfg()["light_token_groups"])
    keep = {r: v for r, v in variant.tokens.items() if r.value.startswith(groups)}
    return variant.model_copy(
        update={"tokens": keep, "causes": {r: c for r, c in variant.causes.items() if r in keep}}
    )


def _snap(value: float, grid: float, max_delta: float) -> float | None:
    """격자 밖이면 가장 가까운 격자 값. 이미 격자 위거나 차이가 크면 None."""
    if value <= 0 or value % grid == 0:
        return None
    target = round(value / grid) * grid or grid
    return target if abs(target - value) <= max_delta else None


def strong_rules(tree: StyleTree, selection: Selection) -> RuleOutput:
    """'강'에서만 더하는 여백 미세 조정과 카드 안 정렬."""
    cfg = _cfg()
    ctx = CheckContext(tree=tree, locked=list(selection.locks.selectors))
    out = RuleOutput()
    width = tree.page.viewport.width
    cards = ctx.cards()
    bands = [
        n
        for n in ctx.nodes()
        if n.tag == "section" or (n.bbox.w >= width * 0.9 and n.tag in ("header", "footer"))
    ]
    for n in [*cards, *bands]:
        for side in _SIDES:
            prop = f"padding-{side}"
            v = px(n.styles.get(prop, "0px")) or 0
            if (new := _snap(v, cfg["grid_px"], cfg["max_delta_px"])) is not None:
                out.decls.append(Decl(n.selector, prop, f"{new:g}px", before=n.styles.get(prop, "")))
    for card in cards:
        texts = [d for d in ctx.descendants(card) if d.text.strip()]
        if card.styles.get("text-align") in _CENTER and len(texts) >= cfg["card_min_texts"]:
            out.decls.append(Decl(card.selector, "text-align", "left", before=card.styles["text-align"]))
    return out
