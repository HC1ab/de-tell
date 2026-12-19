// 진단 화면(#20)의 표시 규칙. 근거 선택자 → 스타일 트리의 bbox (services/worker/worker/collector/README.md 스키마 v1).
import type { Diagnosis, Signal } from "./api.ts";

export type Box = { x: number; y: number; w: number; h: number };
/** 스타일 트리에서 화면에 쓰는 부분만. 전체는 collector/schema.py */
export type StyleTree = {
  page: { viewport: { name: string; width: number; height: number }; doc_width: number; doc_height: number };
  nodes: { selector: string; bbox: Box; visible: boolean }[];
};

export const LEVEL: Record<Diagnosis["pattern_level"], string> = { low: "낮음", medium: "보통", high: "높음" };
export const GROUP: Record<Signal["group"], string> = { removable: "없앨 수 있음", mitigate: "완화만 가능", suggest: "제안만" };
export const GRADE: Record<Signal["grade"], string> = {
  P0: "일반인도 알아봄",
  P1: "디자이너·개발자가 알아봄",
  P2: "완성도 문제",
};

/** 검출된 신호(강도 > 0)를 점수 높은 순으로, 나머지는 따로 */
export function splitSignals(signals: Signal[]) {
  const hits = signals.filter((s) => s.strength > 0).sort((a, b) => b.score - a.score || a.id.localeCompare(b.id));
  const rest = signals.filter((s) => s.strength <= 0);
  return { hits, rest };
}

/**
 * 근거 선택자를 이 뷰포트의 스타일 트리에서 찾아 상자로. 진단은 데스크톱 트리로 하므로
 * 모바일에서는 같은 선택자가 없거나 숨겨졌을 수 있다: hidden으로 센다.
 */
export function boxesFor(tree: StyleTree, selectors: string[]): { boxes: { selector: string; box: Box }[]; hidden: number } {
  const bySelector = new Map(tree.nodes.map((n) => [n.selector, n]));
  const boxes = selectors.flatMap((selector) => {
    const n = bySelector.get(selector);
    return n && n.visible && n.bbox.w > 0 && n.bbox.h > 0 ? [{ selector, box: n.bbox }] : [];
  });
  return { boxes, hidden: selectors.length - boxes.length };
}

export const fmt = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(1));

/** zip 수집에서 빠진 파일 목록을 입력 화면에서 진단 화면으로 넘기는 sessionStorage 키 */
export const missingKey = (projectId: string) => `detell:missing:${projectId}`;
