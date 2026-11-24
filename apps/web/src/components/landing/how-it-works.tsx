"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { ribbon, seg } from "@/lib/landing.ts";
import { useSectionFrame } from "@/lib/use-section-frame.ts";
import { scrollToY } from "./smooth-scroll";

// 두 번째 구간: 스크롤로 한 장씩 넘어가는 3단계 설명 (레퍼런스: nexbank.com).
// 장이 바뀌면 선 리본이 다음 모양으로 시간에 따라 비틀리며 넘어간다 (스크롤 위치에 1:1로 묶지 않음).

const STEPS = [
  {
    word: "Diagnose",
    title: "17가지 신호로 AI 티를 잽니다",
    text: "보라 그라데이션, 기본 글꼴, 가운데 히어로처럼 AI 도구의 기본값을 규칙으로 찾고, 근거가 된 요소까지 화면에서 짚어 줍니다.",
  },
  {
    word: "Choose",
    title: "지킬 것은 잠그고, 방향은 고릅니다",
    text: "브랜드색과 요소를 잠그고 색감, 프리셋, 참고 디자인 중에서 원하는 방향을 정합니다.",
  },
  {
    word: "Restyle",
    title: "배치는 그대로, 서로 다른 3안",
    text: "결과는 CSS 패치라서 빼면 원본으로 돌아갑니다. 구조 보존과 재진단을 통과한 안만 보여 줍니다.",
  },
];

export function HowItWorks() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const word = useRef<HTMLDivElement>(null);
  const shape = useRef(0); // 리본 모양 (목표를 천천히 따라감)
  const [at, setAt] = useState(0);

  const ref = useSectionFrame<HTMLElement>((p, ms) => {
    const i = Math.min(STEPS.length - 1, Math.floor(p * STEPS.length));
    if (i !== at) setAt(i);
    const local = seg(p * STEPS.length - i, 0, 1);
    if (word.current) word.current.style.transform = `translateY(${-50 + (0.5 - local) * 14}%)`;

    // 장마다 정한 모양으로 넘어가되, 멈춰 있어도 살짝 흐른다
    const target = i * 1.15 + local * 0.25;
    shape.current += (target - shape.current) * 0.045;
    const t = shape.current + Math.sin(ms * 0.00035) * 0.04;

    const c = canvas.current;
    const ctx = c?.getContext("2d");
    if (!c || !ctx) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.round(c.clientWidth * dpr);
    const h = Math.round(c.clientHeight * dpr);
    if (c.width !== w || c.height !== h) {
      c.width = w;
      c.height = h;
    }
    ctx.clearRect(0, 0, w, h);
    ctx.lineWidth = 0.8 * dpr;
    ribbon(t, w, h).forEach((d, k) => {
      ctx.strokeStyle = `rgba(250, 250, 250, ${0.07 + (k % 7) * 0.016})`;
      ctx.stroke(new Path2D(d));
    });
  });

  const step = STEPS[at];

  const go = (i: number) => {
    const el = ref.current;
    if (!el) return;
    const top = el.getBoundingClientRect().top + window.scrollY;
    const span = el.offsetHeight - window.innerHeight;
    scrollToY(top + (span * (i + 0.5)) / STEPS.length);
  };

  return (
    <section ref={ref} id="features" aria-label="de-tell이 하는 일" className="relative h-[330vh] bg-black text-[#fafafa]">
      <div className="sticky top-0 h-svh overflow-hidden">
        <canvas ref={canvas} aria-hidden className="absolute inset-0 size-full" />

        {/* 세로로 누운 외곽선 단어. 첫 글자만 코랄로 채운다 */}
        <div ref={word} aria-hidden className="pointer-events-none absolute right-[calc(var(--gutter)+6vw)] top-1/2 hidden -translate-y-1/2 select-none will-change-transform md:block">
          <span
            key={step.word}
            className="block text-[min(26vh,15rem)] font-light leading-none tracking-tight [writing-mode:vertical-rl] rotate-180 animate-[rise_.7s_ease-out]"
            style={{ WebkitTextStroke: "1px rgba(250,250,250,.5)", color: "transparent" }}
          >
            <span style={{ color: "#fafafa", WebkitTextStroke: "0" }}>{step.word[0]}</span>
            {step.word.slice(1)}
          </span>
        </div>

        <div className="relative flex h-full flex-col justify-center px-[var(--gutter)]">
          <div key={at} className="max-w-[48vw]">
            <p className="overflow-hidden text-sm text-[#fafafa]/55">
              <span className="block animate-[rise_.6s_ease-out]">{String(at + 1).padStart(2, "0")}</span>
            </p>
            <h2 className="mt-4 overflow-hidden text-[clamp(2.2rem,4.2vw,7rem)] font-normal leading-[0.98] tracking-[-0.04em]">
              <span className="block animate-[rise_.7s_ease-out]">{step.title}</span>
            </h2>
            <p className="mt-6 max-w-md text-base leading-relaxed text-[#fafafa]/55 animate-[fade_.9s_ease-out]">{step.text}</p>
          </div>

          <div className="absolute bottom-[6vh] left-[var(--gutter)] flex gap-3">
            <button
              type="button"
              onClick={() => go(at - 1)}
              disabled={at === 0}
              aria-label="이전 단계"
              className="grid size-12 place-items-center rounded-full border border-white/35 text-[#fafafa] transition-colors hover:border-white disabled:opacity-30"
            >
              <svg aria-hidden viewBox="0 0 16 16" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M3 10l5-5 5 5" />
              </svg>
            </button>
            <button
              type="button"
              onClick={() => go(at + 1)}
              disabled={at === STEPS.length - 1}
              aria-label="다음 단계"
              className="grid size-12 place-items-center rounded-full border border-white/35 text-[#fafafa] transition-colors hover:border-white disabled:opacity-30"
            >
              <svg aria-hidden viewBox="0 0 16 16" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M3 6l5 5 5-5" />
              </svg>
            </button>
          </div>
        </div>

        <p className="absolute right-[var(--gutter)] top-8 text-xs tabular-nums text-[#fafafa]/55 md:top-1/2 md:-translate-y-1/2" aria-live="polite">
          <span className="text-[#fafafa]">{String(at + 1).padStart(2, "0")}</span> / {String(STEPS.length).padStart(2, "0")}
        </p>
        <Link
          href="/start"
          className="absolute bottom-[6vh] right-[var(--gutter)] text-xs tracking-widest text-[#fafafa]/70 [writing-mode:vertical-rl] hover:text-[#fafafa]"
        >
          내 사이트 진단하기
        </Link>
      </div>
    </section>
  );
}
