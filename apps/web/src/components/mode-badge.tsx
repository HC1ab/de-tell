"use client";

import { useSyncExternalStore } from "react";
import { isDemo, subscribeDemo } from "@/lib/demo.ts";

// 단계 화면 위의 작은 표시: 목업 데이터(NEXT_PUBLIC_MOCK=1) 또는 시연 모드(미리 만든 결과)
export function ModeBadge() {
  const demo = useSyncExternalStore(subscribeDemo, isDemo, () => false);
  const text = process.env.NEXT_PUBLIC_MOCK === "1" ? "목업 데이터" : demo ? "debug ● 시연 모드" : null;
  return text && <p className="mb-3 font-mono text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-ink/55">{text}</p>;
}
