// 랜딩(/)의 스크롤 연출 계산. 화면 코드는 진행도 p(0~1)만 받아 이 함수들로 값을 얻는다.

/** 랜딩 글꼴: 영문은 Montserrat, 한글은 IBM Plex Sans KR (레퍼런스: apekon.com) */
export const LANDING_FONT = "var(--font-mont), var(--font-plex), sans-serif";

export const clamp = (x: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, x));
export const lerp = (a: number, b: number, k: number) => a + (b - a) * k;

/** p가 [a, b] 구간에서 0→1로 가는 정도. 구간 밖이면 0 또는 1 */
export const seg = (p: number, a: number, b: number) => clamp((p - a) / (b - a));

/** 끝이 부드러운 진행 (ease-in-out) */
export const ease = (k: number) => k * k * (3 - 2 * k);

/**
 * 첫 구간 타임라인 (p 기준). 신호를 하나씩 찾고(scan) → 사이트가 확대되며 어두워지고 삼각형 면이 덮고(zoom) →
 * 삼각형이 가운데서부터 떠나며 흰 화면이 드러나고(burst) → 검은 화면으로 넘어간다(reveal).
 * morph는 점수가 내려가는 구간
 */
export const TIMELINE = {
  scan: [0.05, 0.3],
  zoom: [0.33, 0.45],
  burst: [0.45, 0.8],
  reveal: [0.84, 0.95],
  morph: [0.45, 0.9],
} as const;

export const SIGNALS = [
  { id: "S02", name: "그라데이션 남용", weight: 10, target: "hero" },
  { id: "S09", name: "가운데 히어로 + 알약 배지", weight: 8, target: "badge" },
  { id: "S05", name: "기본 글꼴만 사용", weight: 10, target: "title" },
  { id: "S01", name: "보라·인디고 주색", weight: 10, target: "cta" },
  { id: "S03", name: "글래스 카드", weight: 6, target: "cards" },
] as const;
export type SignalTarget = (typeof SIGNALS)[number]["target"];

/** 수정 뒤 남는 점수 (예시) */
export const AFTER_SCORE = 4;

/** 진행도 p에서 각 신호가 발견됐는지, 점수는 얼마인지 */
export function scanState(p: number) {
  const [a, b] = TIMELINE.scan;
  const step = (b - a) / SIGNALS.length;
  const found = SIGNALS.filter((_, i) => p >= a + step * i);
  const before = found.reduce((s, x) => s + x.weight, 0);
  const k = ease(seg(p, ...TIMELINE.morph));
  return { found: new Set(found.map((s) => s.target)), score: Math.round(lerp(before, AFTER_SCORE, k)), k };
}

/**
 * 원통형 캐러셀에서 가운데로부터 offset(카드 칸 수)만큼 떨어진 카드의 자리.
 * 가운데 카드는 정면, 멀어질수록 안쪽으로 휘고 흐려진다.
 */
export function curve(offset: number) {
  const a = clamp(offset, -3, 3);
  return {
    x: a * 112, // % (카드 너비 기준)
    rotate: a * -14, // deg
    z: -(Math.abs(a) ** 1.4) * 120, // px
    opacity: clamp(1.25 - Math.abs(a) * 0.28),
  };
}

/** 캐러셀 위치: 카드마다 스크롤의 절반은 가운데에 멈춰 있고, 나머지 절반 동안 다음 카드로 넘어간다 */
export function snap(pos: number) {
  const i = Math.floor(pos);
  return i + ease(seg(pos - i, 0.25, 0.75));
}
