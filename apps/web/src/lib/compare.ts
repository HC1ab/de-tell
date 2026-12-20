// 3안 비교 화면(#45)의 표시 규칙. 응답 모양은 services/api/api/routes/restyles.py RestyleOut.
import type { Restyle } from "./api.ts";

export type Change = Restyle["changes"][number];
export type Delta = NonNullable<Restyle["signals"]>[number];

export const VARIANT_LABEL: Record<string, string> = { conservative: "보수적", balanced: "균형", bold: "과감" };

/** 가드 종류 (worker/contracts/guards.py GuardKind) */
export const GUARD_LABEL: Record<string, { name: string; help: string }> = {
  preservation: { name: "구조 보존", help: "섹션 배치·글자 넘침이 원본과 같은가" },
  regate: { name: "재진단", help: "같은 검사기로 다시 진단해 없앨 수 있는 P0 신호가 사라졌는가" },
  diversity: { name: "3안 다양성", help: "세 안이 서로 충분히 다른가" },
  cliche: { name: "새 클리셰", help: "고치면서 다른 AI 티를 새로 만들지 않았는가" },
  reference: { name: "참고 디자인", help: "참고 사이트와 너무 비슷하지 않고 원본을 충분히 지켰는가" },
  content: { name: "문구 보존", help: "원본 문구가 빠지거나 바뀌지 않았는가" },
};

/** 사용자 선택 원인 ID (selection 필드 이름 기준) */
const CHOICE_LABEL: Record<string, string> = {
  mood: "색감",
  main_color: "메인 색",
  preset: "프리셋",
  lock: "잠금",
  reference: "참고 디자인",
  "reference.color": "참고 디자인 색",
  "reference.font": "참고 디자인 글꼴",
  "reference.shape": "참고 디자인 모양",
};

export function causeLabel(c: Pick<Change, "cause_type" | "cause_id">, names: Record<string, string>): string {
  if (c.cause_type === "signal") return names[c.cause_id] ? `${c.cause_id} ${names[c.cause_id]}` : c.cause_id;
  return CHOICE_LABEL[c.cause_id] ?? c.cause_id;
}

/** 변경 내역을 원인별로 묶는다. 신호 원인을 먼저 (신호 ID 순), 사용자 선택은 뒤로 */
export function groupChanges(changes: Change[]): { key: string; cause: Pick<Change, "cause_type" | "cause_id">; items: Change[] }[] {
  const groups = new Map<string, { key: string; cause: Pick<Change, "cause_type" | "cause_id">; items: Change[] }>();
  for (const c of changes) {
    const key = `${c.cause_type}:${c.cause_id}`;
    if (!groups.has(key)) groups.set(key, { key, cause: { cause_type: c.cause_type, cause_id: c.cause_id }, items: [] });
    groups.get(key)!.items.push(c);
  }
  const rank = (t: string) => (t === "signal" ? 0 : 1);
  return [...groups.values()].sort((a, b) => rank(a.cause.cause_type) - rank(b.cause.cause_type) || a.cause.cause_id.localeCompare(b.cause.cause_id));
}

/** 신호 하나의 전후 결과 */
export function deltaStatus(d: Pick<Delta, "strength_before" | "strength_after">): "gone" | "less" | "same" | "more" {
  if (d.strength_after <= 0) return "gone";
  if (d.strength_after < d.strength_before) return "less";
  return d.strength_after > d.strength_before ? "more" : "same";
}
export const DELTA_TEXT = { gone: "없앰", less: "줄임", same: "그대로", more: "늘어남" } as const;

/** 색 값이면 견본을 그릴 수 있게 그대로, 아니면 null */
const COLOR = /^(#[0-9a-f]{3,8}|rgba?\(|oklch\(|hsla?\()/i;
export function colorValue(v: string): string | null {
  return COLOR.test(v.trim()) ? v.trim() : null;
}

export const pct = (v: number) => `${Math.round(v * 100)}%`;

/** 고른 안 id를 프로젝트별로 기억해 내보내기 화면에서 다시 찾는다 */
export const restyleKey = (projectId: string) => `detell:restyle:${projectId}`;
