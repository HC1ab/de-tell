"use client";

import Link from "next/link";
import { useMemo } from "react";
import { ribbon, seg } from "@/lib/landing.ts";
import { useScrollProgress } from "@/lib/use-scroll-progress.ts";

// 두 번째 구간: 스크롤 한 번에 한 장씩 넘어가는 3단계 설명. 가는 선 리본이 스크롤에 따라 비틀린다.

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

const W = 1600;
const H = 1000;

export function HowItWorks() {
  const [ref, p] = useScrollProgress<HTMLElement>();
  const at = Math.min(STEPS.length - 1, Math.floor(p * STEPS.length));
  const local = seg(p * STEPS.length - at, 0, 1); // 이 장 안에서의 진행
  const lines = useMemo(() => ribbon(p * 1.6, W, H), [p]);
  const step = STEPS[at];

  const go = (i: number) => {
    const el = ref.current;
    if (!el) return;
    const top = el.getBoundingClientRect().top + window.scrollY;
    const span = el.offsetHeight - window.innerHeight;
    window.scrollTo({ top: top + (span * (i + 0.5)) / STEPS.length, behavior: "smooth" });
  };

  return (
    <section ref={ref} aria-label="de-tell이 하는 일" className="relative h-[330vh] bg-ink text-paper">
      <div className="sticky top-0 h-svh overflow-hidden">
        <svg aria-hidden viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice" className="absolute inset-0 size-full">
          {lines.map((d, i) => (
            <path key={i} d={d} fill="none" stroke="#f4ede0" strokeOpacity={0.08 + (i % 7) * 0.018} strokeWidth={0.8} />
          ))}
        </svg>

        {/* 세로로 누운 외곽선 단어. 첫 글자만 코랄로 채운다 */}
        <div
          aria-hidden
          className="pointer-events-none absolute right-[8%] top-1/2 hidden select-none md:block"
          style={{ transform: `translateY(${-50 + (0.5 - local) * 18}%)` }}
        >
          <span
            key={step.word}
            className="block text-[min(26vh,15rem)] font-light leading-none tracking-tight [writing-mode:vertical-rl] rotate-180 animate-[rise_.7s_ease-out]"
            style={{ WebkitTextStroke: "1px rgba(244,237,224,.55)", color: "transparent" }}
          >
            <span style={{ color: "#ff6b5b", WebkitTextStroke: "0" }}>{step.word[0]}</span>
            {step.word.slice(1)}
          </span>
        </div>

        <div className="relative mx-auto flex h-full max-w-6xl flex-col justify-center px-6">
          <div key={at} className="max-w-xl">
            <p className="overflow-hidden text-sm text-paper/70">
              <span className="block animate-[rise_.6s_ease-out]">{String(at + 1).padStart(2, "0")}</span>
            </p>
            <h2 className="mt-4 overflow-hidden text-4xl font-light leading-tight tracking-tight sm:text-6xl">
              <span className="block animate-[rise_.7s_ease-out]">{step.title}</span>
            </h2>
            <p className="mt-6 max-w-md text-base leading-relaxed text-paper/75 animate-[fade_.9s_ease-out]">{step.text}</p>
          </div>

          <div className="absolute bottom-8 left-6 flex gap-3">
            <button
              type="button"
              onClick={() => go(at - 1)}
              disabled={at === 0}
              aria-label="이전 단계"
              className="grid size-12 place-items-center rounded-full border border-paper/35 text-paper transition-colors hover:border-paper disabled:opacity-30"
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
              className="grid size-12 place-items-center rounded-full border border-paper/35 text-paper transition-colors hover:border-paper disabled:opacity-30"
            >
              <svg aria-hidden viewBox="0 0 16 16" className="size-3.5" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M3 6l5 5 5-5" />
              </svg>
            </button>
          </div>
        </div>

        <p className="absolute right-6 top-8 text-xs tabular-nums text-paper/70 md:top-1/2 md:-translate-y-1/2" aria-live="polite">
          <span className="text-paper">{String(at + 1).padStart(2, "0")}</span> / {String(STEPS.length).padStart(2, "0")}
        </p>
        <Link
          href="/start"
          className="absolute bottom-8 right-6 text-xs tracking-widest text-paper/80 [writing-mode:vertical-rl] hover:text-paper"
        >
          내 사이트 진단하기
        </Link>
      </div>
    </section>
  );
}
