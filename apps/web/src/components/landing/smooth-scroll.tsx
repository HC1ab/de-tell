"use client";

import Lenis from "lenis";
import "lenis/dist/lenis.css";
import { useEffect } from "react";

// 랜딩 전용 관성 스크롤. 바퀴 한 칸에 화면이 뚝 움직이지 않고 미끄러지게 한다.
// 값은 레퍼런스(apekon.com)의 Lenis 설정과 같다. '움직임 줄이기' 설정이면 Lenis가 알아서 끈다.
let instance: Lenis | null = null;

/** 랜딩 안에서 부드럽게 이동할 때 (없으면 기본 스크롤) */
export function scrollToY(y: number) {
  if (instance) instance.scrollTo(y, { duration: 1.2 });
  else window.scrollTo({ top: y, behavior: "smooth" });
}

/** 랜딩의 구간(id)으로 부드럽게 이동 */
export function scrollToSection(id: string) {
  const el = document.getElementById(id);
  if (!el) return;
  if (instance) instance.scrollTo(el, { duration: 1.4 });
  else el.scrollIntoView({ behavior: "smooth" });
  history.replaceState(null, "", `#${id}`);
}

export function SmoothScroll() {
  useEffect(() => {
    instance = new Lenis({ lerp: 0.1, duration: 1.2, smoothWheel: true, autoRaf: true });
    return () => {
      instance?.destroy();
      instance = null;
    };
  }, []);
  return null;
}
