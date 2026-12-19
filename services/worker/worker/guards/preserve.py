"""구조 보존 검증 (PRD 7절, FR-16). 담당: #28

- 텍스트·이미지·링크 100% 동일, DOM 트리와 섹션 순서 동일
- 섹션별 IoU ≥ 0.85 (데스크톱·모바일, 섹션 시작점을 맞춘 뒤 섹션 안에서)
- 페이지 높이 변화 ±15% 이내
실패한 안은 화면에 보여 주지 않는다. 기준값은 config/guards.yaml의 preservation.

섹션 IoU: 섹션과 그 안의 보이는 원소마다 섹션 왼쪽 위를 원점으로 한 상자의 IoU를 재고, 원본 면적으로 가중 평균한다.
원본에서 보이던 원소가 패치 뒤 사라지면 그 원소의 IoU는 0이다.
패치로 숨겨진 글자(보이던 텍스트 → 안 보임)는 실패로 보지 않고 details.hidden_text에 남긴다 (S14 번호 숨김 규칙 때문).
"""

from __future__ import annotations

from worker.collector.schema import BBox, StyleNode, StyleTree
from worker.contracts.guards import GuardKind, GuardResult
from worker.utils.config import load_yaml

_VIEWPORT_KO = {"desktop": "데스크톱", "mobile": "모바일"}


def _area(b: BBox) -> float:
    return max(0.0, b.w) * max(0.0, b.h)


def box_iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    iw = max(0.0, min(ax + aw, bx + bw) - max(ax, bx))
    ih = max(0.0, min(ay + ah, by + bh) - max(ay, by))
    inter = iw * ih
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 1.0


def _visible_children(tree: StyleTree, node: StyleNode) -> list[StyleNode]:
    return [c for c in tree.children(node.id) if c.visible and _area(c.bbox) > 0]


def _block_children(tree: StyleTree, node: StyleNode, min_area: float) -> list[StyleNode]:
    """섹션 후보가 될 자식. 화면 밖(측정용 요소 등)이거나 아주 작은 것(떠 있는 배지 등)은 뺀다."""
    width = tree.page.doc_width or tree.page.viewport.width
    return [
        c
        for c in _visible_children(tree, node)
        if _area(c.bbox) >= min_area
        and c.bbox.y + c.bbox.h > 0
        and c.bbox.x + c.bbox.w > 0
        and c.bbox.x < width
    ]


def _unwrap(tree: StyleTree, node: StyleNode, wrapper_ratio: float, min_area: float):
    """자식이 하나뿐인 감싸개(부모 높이의 wrapper_ratio 이상)를 건너뛰고 (마지막 노드, 그 자식들)."""
    while True:
        kids = _block_children(tree, node, min_area)
        if len(kids) == 1 and kids[0].bbox.h >= wrapper_ratio * max(node.bbox.h, 1):
            node = kids[0]
            continue
        return node, kids


def find_sections(
    tree: StyleTree, wrapper_ratio: float = 0.5, expand_ratio: float = 0.5, min_area_ratio: float = 0.02
) -> list[StyleNode]:
    """페이지를 이루는 큰 블록(섹션) 목록, 위에서 아래 순서.

    min_area_ratio: 화면(뷰포트) 넓이의 이 비율보다 작은 블록은 섹션으로 세지 않는다.
    """
    body = next((n for n in tree.nodes if n.tag == "body"), None)
    if body is None:
        return []
    min_area = min_area_ratio * tree.page.viewport.width * tree.page.viewport.height
    node, kids = _unwrap(tree, body, wrapper_ratio, min_area)
    if not kids:
        return [node]
    doc_h = max(tree.page.doc_height, 1)
    out: list[StyleNode] = []
    for k in kids:
        sub = _unwrap(tree, k, wrapper_ratio, min_area)[1] if k.bbox.h >= expand_ratio * doc_h else []
        if len(sub) >= 2:
            out.extend(sub)  # main처럼 페이지 대부분을 감싼 블록은 (감싸개를 건너뛰고) 한 단계 쪼갠다
        else:
            out.append(k)
    return sorted(out, key=lambda n: (n.bbox.y, n.bbox.x))


def _descendant_ids(tree: StyleTree, root: StyleNode) -> list[int]:
    out, stack = [], [root.id]
    while stack:
        nid = stack.pop()
        out.append(nid)
        stack.extend(c.id for c in tree.children(nid))
    return out


def _section_iou(orig: StyleTree, patched: StyleTree, section: StyleNode) -> float:
    p_section = patched.nodes[section.id]
    ox, oy = section.bbox.x, section.bbox.y
    px_, py = p_section.bbox.x, p_section.bbox.y
    total = weighted = 0.0
    for nid in _descendant_ids(orig, section):
        o, p = orig.nodes[nid], patched.nodes[nid]
        a = _area(o.bbox)
        if not o.visible or a <= 0:
            continue
        total += a
        if not p.visible or _area(p.bbox) <= 0:
            continue
        weighted += a * box_iou(
            (o.bbox.x - ox, o.bbox.y - oy, o.bbox.w, o.bbox.h),
            (p.bbox.x - px_, p.bbox.y - py, p.bbox.w, p.bbox.h),
        )
    return weighted / total if total else 1.0


def _label(section: StyleNode, index: int) -> str:
    name = section.attrs.get("id") or section.tag
    return f"{index + 1}번째 섹션({name})"


def _check_viewport(name: str, orig: StyleTree, patched: StyleTree, cfg: dict) -> tuple[list[str], dict]:
    vp = _VIEWPORT_KO.get(name, name)
    reasons: list[str] = []
    detail: dict = {}

    # 1. DOM 트리 (CSS 패치는 DOM을 바꾸지 않으므로 다르면 렌더 자체가 달라진 것)
    shape_o = [(n.tag, n.selector, n.parent) for n in orig.nodes]
    shape_p = [(n.tag, n.selector, n.parent) for n in patched.nodes]
    if shape_o != shape_p:
        reasons.append(f"{vp}: DOM 트리가 원본과 다름 (원소 {len(orig.nodes)}개 → {len(patched.nodes)}개)")
        detail["dom_changed"] = True
        return reasons, detail

    # 2. 텍스트·이미지·링크
    changed, hidden = [], []
    for o, p in zip(orig.nodes, patched.nodes, strict=True):
        if o.text != p.text or any(o.attrs.get(k) != p.attrs.get(k) for k in cfg["compare_attrs"]):
            changed.append(o.selector)
        elif o.text and o.visible and not p.visible:
            hidden.append(o.selector)
    if changed:
        reasons.append(f"{vp}: 텍스트·이미지·링크가 바뀐 원소 {len(changed)}개")
        detail["content_changed"] = changed[:20]
    if hidden:
        detail["hidden_text"] = hidden[:20]

    # 3. 섹션 순서와 섹션별 IoU
    sections = find_sections(orig, cfg["wrapper_ratio"], cfg["expand_ratio"], cfg["section_min_area_ratio"])
    order_o = [s.id for s in sections]
    order_p = [s.id for s in sorted((patched.nodes[i] for i in order_o), key=lambda n: (n.bbox.y, n.bbox.x))]
    if order_o != order_p:
        reasons.append(f"{vp}: 섹션 순서가 바뀜")
        detail["section_order_changed"] = True
    scores = []
    for i, s in enumerate(sections):
        iou = round(_section_iou(orig, patched, s), 3)
        scores.append({"section": s.selector, "iou": iou})
        if iou < cfg["section_iou_min"]:
            reasons.append(f"{vp}: {_label(s, i)} 겹침률 {iou:.2f} < {cfg['section_iou_min']}")
    detail["sections"] = scores

    # 4. 페이지 높이
    h0, h1 = orig.page.doc_height, patched.page.doc_height
    change = (h1 - h0) / h0 if h0 else 0.0
    detail["height_change"] = round(change, 3)
    if abs(change) > cfg["height_change_max"]:
        reasons.append(f"{vp}: 페이지 높이 {change:+.0%} (허용 ±{cfg['height_change_max']:.0%})")
    return reasons, detail


def check_preservation(original: dict[str, StyleTree], patched: dict[str, StyleTree]) -> GuardResult:
    """키는 뷰포트 이름 ('desktop', 'mobile')."""
    cfg = load_yaml("guards.yaml")["preservation"]
    reasons: list[str] = []
    details: dict = {}
    missing = sorted(set(original) - set(patched))
    if missing:
        reasons.append(f"패치 렌더 결과가 없는 뷰포트: {', '.join(missing)}")
    for name in sorted(set(original) & set(patched)):
        r, d = _check_viewport(name, original[name], patched[name], cfg)
        reasons += r
        details[name] = d
    return GuardResult(kind=GuardKind.PRESERVATION, passed=not reasons, reasons=reasons, details=details)
