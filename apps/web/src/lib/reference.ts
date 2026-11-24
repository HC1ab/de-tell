// 참고 디자인 반영 규칙 (PRD 10.2절, FR-26). 서버 worker/contracts/selection.py의 _check_reference와 같다.
import type { components } from "./api-types";

type S = components["schemas"];
export type RefAttr = S["RefAttr"];
export type StyleDna = S["StyleDna"];
export type StyleDnaOut = S["StyleDnaOut"];
export type StyleDnaPatch = S["StyleDnaPatch"];
export type Strength = 30 | 60 | 90;

export const STRENGTHS: Strength[] = [30, 60, 90];
/** services/api/api/routes/reference.py, config/style.yaml screenshot.max_upload_mb와 같게 */
export const MAX_SHOTS = 3;
export const MAX_SHOT_BYTES = 10 * 1024 * 1024;

export const ATTRS: { id: RefAttr; label: string; help: string }[] = [
  { id: "color", label: "색", help: "원본 역할색과 참고 역할색 사이를 섞습니다" },
  { id: "font", label: "글꼴", help: "비슷한 무료 글꼴로 바꿉니다. 60% 이상에서만" },
  { id: "shape", label: "모양", help: "모서리·그림자 수치를 섞습니다" },
];

export const FONT_CLASS: Record<NonNullable<StyleDna["font_class"]>, string> = {
  serif: "명조·세리프",
  sans: "고딕·산세리프",
  display: "장식 제목체",
  handwriting: "손글씨",
};
export const RADIUS = ["각진 (0~2px)", "살짝 둥근 (4~8px)", "둥근 (12px 이상)"] as const;
export const SHADOW = ["없음", "옅음", "짙음"] as const;
export const DENSITY: Record<NonNullable<StyleDna["density"]>, string> = { tight: "촘촘함", normal: "보통", loose: "넉넉함" };

/** 고른 속성으로 쓸 수 있는 강도: 글꼴은 60% 이상, 세 속성 모두면 60% 이하 */
export function allowedStrengths(attrs: RefAttr[]): Strength[] {
  return STRENGTHS.filter((s) => !(attrs.includes("font") && s < 60) && !(new Set(attrs).size === 3 && s > 60));
}

/** 속성을 바꿔 지금 강도를 못 쓰게 되면 가장 가까운 허용 강도로 */
export function clampStrength(attrs: RefAttr[], s: Strength): Strength {
  const ok = allowedStrengths(attrs);
  return ok.includes(s) ? s : ok.reduce((a, b) => (Math.abs(b - s) < Math.abs(a - s) ? b : a));
}

/** PNG·JPG, 1~3장, 한 장 10MB까지. 문제가 있으면 오류 메시지 */
export function checkShots(files: Pick<File, "name" | "size" | "type">[]): string | null {
  if (files.length === 0) return "스크린샷을 골라 주세요.";
  if (files.length > MAX_SHOTS) return `스크린샷은 ${MAX_SHOTS}장까지 올릴 수 있습니다.`;
  const bad = files.find((f) => !/^image\/(png|jpeg)$/.test(f.type) && !/\.(png|jpe?g)$/i.test(f.name));
  if (bad) return `PNG나 JPG 이미지만 올릴 수 있습니다: ${bad.name}`;
  const big = files.find((f) => f.size > MAX_SHOT_BYTES);
  if (big) return `한 장에 10MB까지 올릴 수 있습니다: ${big.name}`;
  return null;
}
