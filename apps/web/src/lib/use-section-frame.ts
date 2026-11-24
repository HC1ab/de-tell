"use client";

import { useEffect, useRef } from "react";
import { clamp } from "./landing.ts";

/**
 * 긴 구간(ref)의 스크롤 진행도 0~1을 매 프레임 onFrame(p, ms)으로 넘긴다.
 * p는 실제 스크롤 위치를 천천히 따라가는 값이라(관성) 바퀴 한 칸에도 끊기지 않는다.
 * onFrame에서는 React 상태 대신 요소 스타일을 직접 바꾼다 (매 프레임 다시 그리지 않게).
 * 화면에서 멀리 벗어난 구간은 계산하지 않는다.
 */
export function useSectionFrame<T extends HTMLElement>(onFrame: (p: number, ms: number) => void, follow = 0.14) {
  const ref = useRef<T>(null);
  const cb = useRef(onFrame);
  useEffect(() => {
    cb.current = onFrame;
  });

  useEffect(() => {
    let raf = 0;
    let p = -1;
    const loop = (ms: number) => {
      raf = requestAnimationFrame(loop);
      const el = ref.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      const vh = window.innerHeight;
      if (r.bottom < -vh || r.top > vh * 2) return;
      const total = r.height - vh;
      const target = total > 0 ? clamp(-r.top / total) : 0;
      p = p < 0 ? target : p + (target - p) * follow;
      if (Math.abs(target - p) < 1e-4) p = target;
      cb.current(p, ms);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [follow]);

  return ref;
}
