// 요금제 상태. 진단·3안 비교는 무료이고 내보내기는 프로 요금제에서만 열린다.
// shortcut: 결제 서버가 없어 브라우저(localStorage)에 프로 여부만 저장한다. 실제 결제(PG)를 붙이면 서버의 구독 상태로 바꾼다.
export const PLAN_KEY = "detell-plan";
export const PRO_PRICE = "9,900원";

export const isPro = () => typeof window !== "undefined" && localStorage.getItem(PLAN_KEY) === "pro";
const listeners = new Set<() => void>();
export const subscribePlan = (f: () => void) => (listeners.add(f), () => void listeners.delete(f));
export function setPro(on: boolean) {
  if (on) localStorage.setItem(PLAN_KEY, "pro");
  else localStorage.removeItem(PLAN_KEY);
  listeners.forEach((f) => f());
}
