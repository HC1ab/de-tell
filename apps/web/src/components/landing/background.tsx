"use client";

import { Silk } from "./silk";

/**
 * 랜딩·입력·요금제 페이지 뒤에 고정된 비단 배경 하나 (레퍼런스: apekon.com의 화면 고정 WebGL 캔버스).
 * 구간들은 투명해서 어디서나 이 배경이 보인다. 변신 구간(#morph)이 화면을 다 덮을 때는 그리지 않는다.
 */
export function Background() {
  const bright = () => {
    const morph = document.getElementById("morph");
    if (!morph) return 1;
    const r = morph.getBoundingClientRect();
    return r.top <= 0 && r.bottom >= window.innerHeight ? 0 : 1;
  };
  return <Silk fixed bright={bright} className="-z-10" />;
}
