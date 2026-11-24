"use client";

import { useEffect, useRef } from "react";
import { createSilk } from "@/lib/silk-gl.ts";

/**
 * 비단 주름 배경. invert면 흰 바탕의 음화. 화면에 보이고 bright()가 0보다 클 때만 그린다.
 * 빛은 마우스를 천천히 따라간다.
 * bright는 매 프레임 읽으므로 부모가 ref 값으로 밝기를 바꿀 수 있다.
 */
export function Silk({
  bright = () => 1,
  invert = false,
  fixed = false,
  className = "",
}: {
  bright?: () => number;
  invert?: boolean;
  /** 화면에 고정 (페이지 전체 뒤 배경) */
  fixed?: boolean;
  className?: string;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const getBright = useRef(bright);
  const invertRef = useRef(invert);
  useEffect(() => {
    getBright.current = bright;
    invertRef.current = invert;
  });

  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    let quad: ReturnType<typeof createSilk> = null;
    try {
      quad = createSilk(c);
    } catch {
      quad = null; // 셰이더를 못 쓰면 검은 바탕만 남는다
    }
    if (!quad) return;
    let visible = false;
    let raf = 0;
    const mouse = { x: 0.5, y: 0.6 };
    const eased = { x: 0.5, y: 0.6 };
    const onMove = (e: PointerEvent) => {
      mouse.x = e.clientX / window.innerWidth;
      mouse.y = 1 - e.clientY / window.innerHeight;
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(c);
    const loop = (ms: number) => {
      raf = requestAnimationFrame(loop);
      const b = getBright.current();
      eased.x += (mouse.x - eased.x) * 0.05;
      eased.y += (mouse.y - eased.y) * 0.05;
      if (visible && b > 0) quad.render({ uTime: ms, uBright: b, uInvert: invertRef.current ? 1 : 0, uPx: eased.x, uPy: eased.y });
    };
    raf = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf);
      io.disconnect();
      window.removeEventListener("pointermove", onMove);
      quad.destroy();
    };
  }, []);

  return (
    <canvas
      ref={canvas}
      aria-hidden
      className={`pointer-events-none inset-0 ${fixed ? "fixed h-svh w-full" : "absolute size-full"} ${className}`}
    />
  );
}
