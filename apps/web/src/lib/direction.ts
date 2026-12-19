// 방향 고르기 화면(#32·#33)의 규칙. 잠금·색감·프리셋·참고 디자인 선택을 POST /restyles 본문(Selection)으로 묶는다 (PRD 10.1절).
import type { components } from "./api-types";
import type { StyleTree } from "./diagnosis.ts";
import type { ReferenceChoice } from "@/components/reference-panel";

type S = components["schemas"];
export type Selection = S["Selection"];
export type Mood = S["Mood"];
export type PresetId = S["Preset"];
export type Strength = S["Strength"];
export type PresetOut = S["PresetOut"];
export type PresetsOut = S["PresetsOut"];
export type RestyleStarted = S["RestyleStarted"];

/** 진단 화면 트리보다 더 쓰는 필드 (collector/schema.py StyleNode) */
export type FullNode = StyleTree["nodes"][number] & {
  id: number;
  parent: number | null;
  tag: string;
  text?: string;
  styles?: Record<string, string>;
};
export type FullTree = Omit<StyleTree, "nodes"> & { nodes: FullNode[] };

/* ---------- 색 (OKLCH). 서버 worker/utils의 색 변환과 같은 식 (Björn Ottosson OKLab) ---------- */

export type Oklch = { l: number; c: number; h: number };

const toLinear = (v: number) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
const toSrgb = (v: number) => (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055);

export function hexToOklch(hex: string): Oklch {
  const n = parseInt(hex.slice(1), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => toLinear(v / 255));
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s;
  const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
  const B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
  return { l: L, c: Math.hypot(A, B), h: ((Math.atan2(B, A) * 180) / Math.PI + 360) % 360 };
}

export function oklchToHex({ l: L, c, h }: Oklch): string {
  const A = c * Math.cos((h * Math.PI) / 180);
  const B = c * Math.sin((h * Math.PI) / 180);
  const l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3;
  const m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3;
  const s = (L - 0.0894841775 * A - 1.291485548 * B) ** 3;
  const rgb = [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ];
  return `#${rgb.map((v) => Math.round(Math.min(1, Math.max(0, toSrgb(v))) * 255).toString(16).padStart(2, "0")).join("")}`;
}

/** 계산된 스타일 색 → #rrggbb. 반투명(알파 0.5 미만)·투명·모르는 형식은 null */
export function parseCssColor(v: string | undefined): string | null {
  if (!v) return null;
  const s = v.trim().toLowerCase();
  if (/^#[0-9a-f]{6}$/.test(s)) return s;
  const num = (x: string) => (x.endsWith("%") ? parseFloat(x) / 100 : parseFloat(x));
  let m = /^rgba?\(([^)]+)\)$/.exec(s);
  if (m) {
    const [r, g, b, a = "1"] = m[1].split(/[\s,/]+/).filter(Boolean);
    if (num(a) < 0.5) return null;
    return `#${[r, g, b].map((x) => Math.round(Math.min(255, Math.max(0, parseFloat(x)))).toString(16).padStart(2, "0")).join("")}`;
  }
  // Tailwind v4 같은 oklch() 선언은 계산값도 oklch()로 나온다
  m = /^oklch\(([^)]+)\)$/.exec(s);
  if (m) {
    const [l, c, h, a = "1"] = m[1].split(/[\s/]+/).filter(Boolean);
    if (num(a) < 0.5) return null;
    return oklchToHex({ l: num(l), c: parseFloat(c), h: parseFloat(h) || 0 });
  }
  return null;
}

/* ---------- 잠금 (#32, FR-06·07) ---------- */

/** 무채색(흰·회·검)은 브랜드색 후보에서 뺀다 */
const MIN_BRAND_CHROMA = 0.04;
/** 글자색은 면적 대신 상자 면적의 이 비율만큼 센다 (글자는 상자를 다 칠하지 않음) */
const TEXT_AREA = 0.2;

/**
 * 브랜드색 후보: 가장 넓게 쓰인 비배경색 (PRD 10.1절). 페이지 바탕(html·body 배경)과 무채색은 뺀다.
 * shortcut: 그라데이션(background-image)과 테두리 색은 세지 않는다. 후보가 자주 틀리면 서버 bind_tokens(#25) 결과로 바꿀 것.
 */
export function brandCandidates(tree: FullTree, limit = 3): { hex: string; share: number }[] {
  const area = new Map<string, number>();
  const add = (hex: string | null, a: number) => {
    if (hex && a > 0 && hexToOklch(hex).c >= MIN_BRAND_CHROMA) area.set(hex, (area.get(hex) ?? 0) + a);
  };
  for (const n of tree.nodes) {
    if (!n.visible || !n.styles) continue;
    const a = n.bbox.w * n.bbox.h;
    if (n.tag !== "html" && n.tag !== "body") add(parseCssColor(n.styles["background-color"]), a);
    if (n.text) add(parseCssColor(n.styles.color), a * TEXT_AREA);
  }
  const total = [...area.values()].reduce((x, y) => x + y, 0);
  return [...area]
    .sort((a, b) => b[1] - a[1])
    .slice(0, limit)
    .map(([hex, a]) => ({ hex, share: a / total }));
}

/** S01 보라·인디고 주색 범위 (config/signals.yaml S01 params) */
export function isS01Color(hex: string): boolean {
  const { c, h } = hexToOklch(hex);
  return c >= 0.08 && h >= 270 && h <= 310;
}

/** 이 점을 덮는 가장 안쪽 요소 (문서 좌표). 화면에 안 보이는 요소와 html·body는 고르지 않는다 */
export function pickNode(tree: FullTree, x: number, y: number): FullNode | null {
  let best: FullNode | null = null;
  for (const n of tree.nodes) {
    const b = n.bbox;
    if (!n.visible || n.tag === "html" || n.tag === "body" || b.w <= 0 || b.h <= 0) continue;
    if (x < b.x || y < b.y || x > b.x + b.w || y > b.y + b.h) continue;
    if (!best || b.w * b.h <= best.bbox.w * best.bbox.h) best = n;
  }
  return best;
}

export function parentNode(tree: FullTree, node: FullNode): FullNode | null {
  const p = tree.nodes.find((n) => n.id === node.parent);
  return p && p.tag !== "html" && p.tag !== "body" ? p : null;
}

const TAG_LABEL: Record<string, string> = {
  header: "머리글",
  nav: "메뉴",
  section: "섹션",
  footer: "바닥글",
  main: "본문",
  aside: "곁글",
  article: "글",
  form: "입력 양식",
  a: "링크",
  button: "버튼",
  img: "이미지",
  h1: "제목",
  h2: "제목",
  h3: "제목",
  p: "문단",
  ul: "목록",
  li: "목록 항목",
  div: "묶음",
};

/** 잠금 목록에 보일 이름: '섹션: 첫 글자 30자' */
export function nodeLabel(tree: FullTree, node: FullNode): string {
  const kind = TAG_LABEL[node.tag] ?? node.tag;
  const prefix = `${node.selector} > `;
  const text = node.text || tree.nodes.find((n) => n.text && n.selector.startsWith(prefix))?.text || "";
  return text ? `${kind}: ${text.length > 30 ? `${text.slice(0, 30)}…` : text}` : kind;
}

/** 키보드로도 잠글 수 있게 고를 섹션: body(또는 main) 바로 아래의 보이는 큰 덩어리 */
export function sectionNodes(tree: FullTree): FullNode[] {
  const roots = new Set(tree.nodes.filter((n) => n.tag === "body" || n.tag === "main").map((n) => n.id));
  return tree.nodes.filter(
    (n) => n.visible && n.parent !== null && roots.has(n.parent) && n.tag !== "main" && n.bbox.h >= 40 && n.bbox.w > 0,
  );
}

/* ---------- 색감·프리셋 (#33, FR-08·09) ---------- */

/** 칩에 보일 대표 색: config/palette.yaml moods의 hue_default와 primary·accent l·c 범위 가운데, accent는 첫 offset */
export const MOODS: { id: Mood; label: string; help: string; swatch: [string, string] }[] = (
  [
    ["warm", "따뜻한", "주황·호박·테라코타", 45, [0.535, 0.13], 35, [0.67, 0.115]],
    ["calm", "차분한", "청록·파랑, 낮은 채도", 225, [0.475, 0.075], -35, [0.64, 0.07]],
    ["vivid", "선명한", "높은 채도, 대비 강하게", 25, [0.58, 0.215], 150, [0.71, 0.185]],
    ["mono", "모노톤", "무채색 + 포인트 하나", 250, [0.29, 0.0175], 0, [0.605, 0.06]],
    ["pastel", "파스텔", "밝고 부드러운 면", 350, [0.64, 0.09], 60, [0.78, 0.08]],
    ["natural", "자연색", "흙·올리브·세이지", 135, [0.475, 0.085], -95, [0.615, 0.1]],
  ] as const
).map(([id, label, help, h, [pl, pc], off, [al, ac]]) => ({
  id,
  label,
  help,
  swatch: [oklchToHex({ l: pl, c: pc, h }), oklchToHex({ l: al, c: ac, h: (h + off + 360) % 360 })],
}));

/** 색감: 무드 칩 하나 또는 메인 색 직접 입력. 고르지 않으면 null (원본 브랜드색을 씨앗으로) */
export type ColorChoice = { kind: "mood"; mood: Mood } | { kind: "main"; hex: string } | null;

/**
 * 고정한 색(잠근 색·메인 색)이 프리셋의 강조색 범위 밖이면 그 색들. 10.1절 충돌 표 3번:
 * 잠금을 지키고 프리셋 범위를 줄인다는 알림에 쓴다. 상대 범위(relative)·제한 없음(any)은 원본 색 기준이라 충돌하지 않는다.
 */
export function presetHueConflicts(preset: PresetOut, fixed: string[]): string[] {
  const hue = preset.ranges.accent_hue as { ranges?: [number, number][] } | undefined;
  if (!hue?.ranges) return [];
  const inside = (h: number) => hue.ranges!.some(([lo, hi]) => (lo <= hi ? h >= lo && h <= hi : h >= lo || h <= hi));
  return fixed.filter((hex) => {
    const { c, h } = hexToOklch(hex);
    return c >= MIN_BRAND_CHROMA && !inside(h);
  });
}

/** 수정 강도 (#54, FR-11, PRD 7절). 범위 설명은 config/rules.yaml strength와 같게 */
export const STRENGTHS: { id: Strength; label: string; help: string }[] = [
  { id: "light", label: "약", help: "색과 글꼴만 바꿉니다" },
  { id: "medium", label: "중", help: "모서리·그림자·테두리·아이콘, 정렬과 모션까지" },
  { id: "strong", label: "강", help: "중에 더해 여백과 카드 안 글 정렬까지" },
];

/* ---------- 선택값 묶기 ---------- */

export function buildSelection({
  lockColors,
  lockSelectors,
  color,
  preset,
  reference,
  strength = "medium",
}: {
  lockColors: string[];
  lockSelectors: string[];
  color: ColorChoice;
  preset: PresetId | null;
  reference: ReferenceChoice;
  strength?: Strength;
}): Selection {
  const useRef = !!reference.dnaId && reference.attrs.length > 0;
  return {
    locks: { colors: lockColors, selectors: lockSelectors },
    mood: color?.kind === "mood" ? color.mood : null,
    main_color: color?.kind === "main" ? color.hex : null,
    preset,
    reference_dna_id: useRef ? reference.dnaId : null,
    reference_attrs: useRef ? reference.attrs : [],
    reference_strength: useRef ? reference.strength : null,
    strength,
  };
}

/** 생성한 선택 id를 프로젝트별로 기억해 단계 이동(3안 비교·내보내기)에서 다시 찾는다 */
export const selectionKey = (projectId: string) => `detell:selection:${projectId}`;
