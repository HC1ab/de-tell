"use client";

import { useRouter } from "next/navigation";
import { useSyncExternalStore } from "react";
import { isPro, PRO_PRICE, setPro, subscribePlan } from "@/lib/plan.ts";

// 요금제의 프로 결제 버튼. 내보내기 화면에서 ?next=로 넘어오면 결제 뒤 그 화면으로 돌아간다.
export function ProCheckout() {
  const router = useRouter();
  const pro = useSyncExternalStore(subscribePlan, isPro, () => false);

  if (pro)
    return (
      <p className="mt-[3vh] self-end text-right text-[clamp(12px,0.7vw,17px)]">
        Pro 사용 중
        <button type="button" onClick={() => setPro(false)} className="ml-3 text-[#fafafa]/55 underline hover:text-[#fafafa]">
          해지
        </button>
      </p>
    );

  const pay = () => {
    setPro(true);
    const next = new URLSearchParams(window.location.search).get("next");
    if (next?.startsWith("/")) router.push(next);
  };
  return (
    <div className="mt-[3vh] flex flex-col items-end gap-1.5">
      <button
        type="button"
        onClick={pay}
        className="rounded-full bg-[#fafafa] px-[1.1em] py-[0.45em] text-[clamp(12px,0.7vw,17px)] font-medium text-black transition-opacity hover:opacity-85"
      >
        {PRO_PRICE} 결제하기
      </button>
      <span className="text-[clamp(10px,0.55vw,13px)] text-[#fafafa]/55">시연용 결제입니다. 실제로 청구되지 않습니다.</span>
    </div>
  );
}
