"""참고 디자인 양방향 가드 (PRD 10.2절, FR-18). 담당: #44

원본 쪽은 보존 검증 결과를 재사용하고, 참고 쪽은 에셋 해시 일치 0개·스타일 벡터 2축 이상 다름·
(URL 참고만) 배치 유사도 증가 없음을 본다. 미달이면 details에 낮출 반영 강도를 넣는다.

- 에셋: 결과 페이지의 이미지 주소(img src, background-image url())와 문구(텍스트, ::before·::after content)를
  해시해 참고 페이지 것과 하나라도 같으면 실패. 원본 트리를 주면 패치가 원본에 없던 에셋을 넣었는지도 본다
  (스크린샷 참고는 참고 쪽 트리가 없어서 이 검사만 한다)
- 구조 (URL 참고만): 섹션 상자(페이지 폭·높이로 정규화)를 참고 페이지 섹션과 짝지은 IoU 평균을 배치 유사도로 보고,
  수정 후가 수정 전보다 layout_tolerance 넘게 늘면 실패
- 스타일 거리: 6축 중 참고 DNA와 다른 축이 2개 이상. DNA에 값이 없는 축(사용자가 비운 축)은 다르다고 보지 않는다
- 미달이면 details.lower_strength_to에 한 단계 낮은 강도. 30%에서도 미달이면 details.hide = True와 안내 문장
기준값은 config/guards.yaml의 reference.
"""

from __future__ import annotations

import hashlib
import re

from worker.collector.schema import StyleTree
from worker.contracts.dna import StyleDna
from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.style import StyleVector
from worker.guards.preserve import box_iou, find_sections
from worker.utils.config import load_yaml
from worker.utils.style_axes import hue_distance, oklch_raw, palette_temperature

_URL = re.compile(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)")
_SPACE = re.compile(r"\s+")


def _h(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:16]


def assets(tree: StyleTree, text_min: int) -> tuple[set[str], set[str]]:
    """(이미지 주소 해시, 문구 해시). 이미지 주소는 쿼리를 뺀 경로로 비교한다."""
    images, texts = set(), set()
    for n in tree.nodes:
        if n.tag == "img" and n.attrs.get("src"):
            images.add(_h(n.attrs["src"].split("?")[0]))
        for bg in [n.styles.get("background-image", "")] + [
            p.get("background-image", "") for p in n.pseudo.values()
        ]:
            for u in _URL.findall(bg or ""):
                if not u.startswith("data:"):
                    images.add(_h(u.split("?")[0]))
        chunks = [n.text] + [p.get("content", "").strip("\"'") for p in n.pseudo.values()]
        for t in chunks:
            t = _SPACE.sub(" ", t or "").strip()
            if len(t) >= text_min:
                texts.add(_h(t.lower()))
    return images, texts


def layout_similarity(a: StyleTree, b: StyleTree) -> float:
    """두 페이지 섹션 배치의 비슷한 정도 0~1. a의 섹션마다 b에서 가장 겹치는 섹션의 IoU를 평균."""

    def boxes(t: StyleTree) -> list[tuple[float, float, float, float]]:
        w, h = max(t.page.doc_width, 1), max(t.page.doc_height, 1)
        return [(s.bbox.x / w, s.bbox.y / h, s.bbox.w / w, s.bbox.h / h) for s in find_sections(t)]

    ba, bb = boxes(a), boxes(b)
    if not ba or not bb:
        return 0.0
    return sum(max(box_iou(x, y) for y in bb) for x in ba) / len(ba)


def dna_axes(dna: StyleDna) -> dict[str, object]:
    """DNA를 스타일 벡터 축 값으로. 알 수 없는 축은 넣지 않는다."""
    out: dict[str, object] = {}
    by_role = {c.role: c.hex for c in dna.palette}
    accent = by_role.get("accent") or by_role.get("primary")
    o = oklch_raw(accent) if accent else None
    if o and o[2] is not None:
        out["accent_hue"] = o[2]
    if dna.palette:
        out["temperature"] = palette_temperature((c.hex, c.area) for c in dna.palette)
    for axis in ("font_class", "radius", "shadow", "density"):
        if getattr(dna, axis) is not None:
            out[axis] = getattr(dna, axis)
    return out


def differing_axes(result: StyleVector, dna: StyleDna, hue_min: float) -> list[str]:
    """결과가 참고 DNA와 다른 축 ('참고와 다른 축 수' 화면 표시)."""
    diff = []
    for axis, ref in dna_axes(dna).items():
        mine = getattr(result, axis)
        if axis == "accent_hue":
            if hue_distance(mine, ref) >= hue_min:
                diff.append(axis)
        elif mine != ref:
            diff.append(axis)
    return diff


def _lower(strength: int | None, steps: list[int]) -> int | None:
    if strength is None:
        return None
    lower = [s for s in steps if s < strength]
    return max(lower) if lower else None


def check_reference(
    result_vector: StyleVector,
    dna: StyleDna,
    patched: dict[str, StyleTree],
    reference_tree: StyleTree | None = None,
    *,
    original: dict[str, StyleTree] | None = None,
    preservation: GuardResult | None = None,
    strength: int | None = None,
) -> GuardResult:
    """reference_tree는 URL 참고일 때만 (배치 유사도 비교용).

    original: 원본 트리 (뷰포트별). 주면 패치가 새 에셋을 넣었는지와 배치 유사도 '수정 전' 값을 본다
    preservation: 같은 안의 보존 검증 결과 (원본 쪽 검사로 재사용)
    strength: 이번 안의 반영 강도 (미달 시 낮출 강도 계산용)
    """
    cfg = load_yaml("guards.yaml")["reference"]
    reasons: list[str] = []
    details: dict = {}

    # 원본 쪽: 보존 검증
    if preservation is not None:
        details["preservation_passed"] = preservation.passed
        if not preservation.passed:
            reasons.append("원본 쪽: 구조 보존 검증을 통과하지 못함")

    # 참고 쪽: 에셋
    desktop = patched.get("desktop") or next(iter(patched.values()), None)
    if desktop is not None:
        imgs, texts = assets(desktop, cfg["text_min_chars"])
        if reference_tree is not None:
            r_imgs, r_texts = assets(reference_tree, cfg["text_min_chars"])
            shared = len(imgs & r_imgs) + len(texts & r_texts)
            details["asset_matches"] = shared
            if shared:
                reasons.append(f"참고 쪽: 참고 페이지와 같은 이미지·문구 {shared}개")
        if original and original.get("desktop") is not None:
            o_imgs, o_texts = assets(original["desktop"], cfg["text_min_chars"])
            added = len(imgs - o_imgs) + len(texts - o_texts)
            details["assets_added_by_patch"] = added
            if added:
                reasons.append(f"참고 쪽: 패치가 원본에 없던 이미지·문구 {added}개를 넣음")

    # 참고 쪽: 구조 (URL 참고만)
    if (
        reference_tree is not None
        and desktop is not None
        and original
        and original.get("desktop") is not None
    ):
        before = layout_similarity(original["desktop"], reference_tree)
        after = layout_similarity(desktop, reference_tree)
        details["layout_similarity"] = {"before": round(before, 3), "after": round(after, 3)}
        if after > before + cfg["layout_tolerance"]:
            reasons.append(f"참고 쪽: 참고 페이지와 배치가 더 비슷해짐 ({before:.2f} → {after:.2f})")

    # 참고 쪽: 스타일 거리
    diff = differing_axes(result_vector, dna, cfg["hue_diff_min"])
    details["different_axes"] = diff
    details["different_axes_count"] = len(diff)
    if len(diff) < cfg["style_diff_axes_min"]:
        reasons.append(
            f"참고 쪽: 참고 디자인과 다른 스타일 축이 {len(diff)}개 (최소 {cfg['style_diff_axes_min']}개)"
        )

    if reasons:
        lower = _lower(strength, cfg["strength_steps"])
        details["lower_strength_to"] = lower
        if lower is None:
            details["hide"] = True
            reasons.append(
                "가장 낮은 강도에서도 기준을 넘지 못해 이 안은 숨깁니다. 반영할 속성을 줄여 보세요."
            )
    return GuardResult(kind=GuardKind.REFERENCE, passed=not reasons, reasons=reasons, details=details)
