"use client";

import { useRef, useState, type CSSProperties } from "react";
import { curve, ease, seg, snap } from "@/lib/landing.ts";
import { useSectionFrame } from "@/lib/use-section-frame.ts";

// 세 번째 구간: 사례 캐러셀 (레퍼런스: pivenilya.com). 위치는 스크롤을 관성 있게 따라가고 카드마다 가운데에서 멈춘다.
// 카드가 가운데로 오면 AI 티 나는 원본이 프리셋으로 고친 모습으로 바뀐다.
// 가게와 점수는 모두 가상의 예시다. 실제 결과(#35)가 나오면 사이트 주인의 동의를 받은 사례로 바꾼다.

type Look = {
  bg: string;
  fg: string;
  sub: string;
  accent: string;
  accentText: string;
  tile: CSSProperties;
  font: string;
  weight: number;
  radius: number;
  align: "left" | "center";
  rule?: boolean;
};

const BEFORE: Look = {
  bg: "radial-gradient(70% 60% at 50% 0%, #7c3aedcc, transparent 70%), radial-gradient(50% 60% at 90% 80%, #db2777aa, transparent 70%), #0c0a1f",
  fg: "#ffffff",
  sub: "#c4b5fd",
  accent: "linear-gradient(90deg, #7c3aed, #4f46e5)",
  accentText: "#ffffff",
  tile: { background: "rgba(255,255,255,.07)", border: "1px solid rgba(255,255,255,.15)", borderRadius: 14 },
  font: "var(--font-inter)",
  weight: 700,
  radius: 999,
  align: "center",
};

const CASES: { name: string; kind: string; preset: string; title: string; score: [number, number]; look: Look }[] = [
  {
    name: "새벽 서점",
    kind: "동네 책방",
    preset: "에디토리얼",
    title: "밤새 고른 책을 아침에",
    score: [64, 8],
    look: {
      bg: "#f6f1e7",
      fg: "#1d1d1b",
      sub: "#55524b",
      accent: "#1d1d1b",
      accentText: "#f6f1e7",
      tile: { borderTop: "1px solid #1d1d1b", borderRadius: 0 },
      font: "var(--font-batang), serif",
      weight: 400,
      radius: 0,
      align: "left",
      rule: true,
    },
  },
  {
    name: "소담 베이커리",
    kind: "빵집",
    preset: "따뜻한 동네 가게",
    title: "오늘 구운 빵, 오늘만",
    score: [58, 6],
    look: {
      bg: "#fbe9d0",
      fg: "#5a3a22",
      sub: "#7d5a40",
      accent: "#e07a3f",
      accentText: "#3a2412",
      tile: { background: "#fff6e9", borderRadius: 16 },
      font: "var(--font-plex)",
      weight: 600,
      radius: 14,
      align: "left",
    },
  },
  {
    name: "루프",
    kind: "개발자 도구",
    preset: "테크 미니멀",
    title: "배포 로그를 한 줄로",
    score: [71, 9],
    look: {
      bg: "#fafafa",
      fg: "#111418",
      sub: "#5b6470",
      accent: "#111418",
      accentText: "#fafafa",
      tile: { border: "1px solid #dcdfe3", borderRadius: 4 },
      font: '"SF Mono", ui-monospace, Menlo, monospace',
      weight: 500,
      radius: 4,
      align: "left",
    },
  },
  {
    name: "오렌지 레코드",
    kind: "중고 음반 가게",
    preset: "레트로 포스터",
    title: "판을 고르는 토요일",
    score: [49, 5],
    look: {
      bg: "#f3d9a4",
      fg: "#1d2a44",
      sub: "#3c4660",
      accent: "#c8331f",
      accentText: "#fff3dc",
      tile: { border: "3px solid #1d2a44", borderRadius: 0, background: "#f8e6bf" },
      font: "var(--font-plex)",
      weight: 700,
      radius: 0,
      align: "left",
    },
  },
  {
    name: "모듈 스튜디오",
    kind: "가구 공방",
    preset: "브루탈리즘",
    title: "나사 네 개로 끝",
    score: [66, 7],
    look: {
      bg: "#f2f2f2",
      fg: "#000000",
      sub: "#222222",
      accent: "#ffe14d",
      accentText: "#000000",
      tile: { border: "2px solid #000", borderRadius: 0, boxShadow: "4px 4px 0 #000", background: "#fff" },
      font: "var(--font-plex)",
      weight: 600,
      radius: 0,
      align: "left",
    },
  },
  {
    name: "마당 도예",
    kind: "도예 공방",
    preset: "손맛 핸드메이드",
    title: "손자국이 남은 그릇",
    score: [55, 6],
    look: {
      bg: "#efe6da",
      fg: "#3f4a35",
      sub: "#5d6652",
      accent: "#3f4a35",
      accentText: "#efe6da",
      tile: { background: "#e5d7c4", borderRadius: "18px 6px 20px 8px" },
      font: "var(--font-gaegu), cursive",
      weight: 400,
      radius: 20,
      align: "left",
    },
  },
];

function MiniSite({ name, title, look }: { name: string; title: string; look: Look }) {
  const center = look.align === "center";
  return (
    <div className="absolute inset-0 flex flex-col p-[6%]" style={{ background: look.bg, color: look.fg, fontFamily: look.font }}>
      <div className="flex items-center justify-between text-[0.7em]">
        <span style={{ fontWeight: 600 }}>{name}</span>
        <span className="flex gap-[0.8em] opacity-70">
          <span>메뉴</span>
          <span>오시는 길</span>
        </span>
      </div>
      {look.rule && <div className="mt-[3%] h-px" style={{ background: look.fg }} />}
      <div className={`flex flex-1 flex-col justify-center gap-[0.6em] ${center ? "items-center text-center" : "items-start"}`}>
        <p
          className="text-[1.9em] leading-[1.1] tracking-tight"
          style={
            center
              ? { fontWeight: look.weight, backgroundImage: "linear-gradient(90deg,#c4b5fd,#f0abfc)", WebkitBackgroundClip: "text", color: "transparent" }
              : { fontWeight: look.weight }
          }
        >
          {title}
        </p>
        <p className="text-[0.75em]" style={{ color: look.sub }}>
          {center ? "✨ AI로 더 빠르게, 더 스마트하게" : "가게 소개 한 줄은 그대로 둡니다"}
        </p>
        <span className="mt-[0.3em] px-[1.2em] py-[0.5em] text-[0.7em]" style={{ background: look.accent, color: look.accentText, borderRadius: look.radius }}>
          둘러보기
        </span>
      </div>
      <div className="grid grid-cols-3 gap-[4%]">
        {[0, 1, 2].map((i) => (
          <div key={i} className="h-[2.6em]" style={look.tile} />
        ))}
      </div>
    </div>
  );
}

export function Cases() {
  const cards = useRef<(HTMLLIElement | null)[]>([]);
  const fixes = useRef<(HTMLDivElement | null)[]>([]);
  const pos = useRef(0);
  const [at, setAt] = useState(0);

  const ref = useSectionFrame<HTMLElement>((p) => {
    const target = snap(p * (CASES.length - 1) * 0.999);
    pos.current += (target - pos.current) * 0.09;
    if (Math.abs(target - pos.current) < 1e-4) pos.current = target;
    const i = Math.round(pos.current);
    if (i !== at) setAt(i);
    CASES.forEach((_, k) => {
      const off = k - pos.current;
      const { x, rotate, z, opacity } = curve(off);
      const el = cards.current[k];
      if (el) {
        el.style.transform = `translate(-50%, -50%) translateX(${x}%) translateZ(${z}px) rotateY(${rotate}deg)`;
        el.style.opacity = String(opacity);
        el.style.zIndex = String(10 - Math.round(Math.abs(off)));
      }
      const fix = fixes.current[k];
      if (fix) {
        const focus = ease(seg(1 - Math.abs(off), 0.35, 1));
        fix.style.clipPath = `inset(0 ${100 - focus * 100}% 0 0)`;
      }
    });
  });

  const now = CASES[at];

  return (
    <section ref={ref} id="cases" aria-labelledby="cases-title" className="relative h-[520vh] bg-black text-[#fafafa]">
      <div className="sticky top-0 flex h-svh flex-col overflow-hidden">
        <header className="w-full px-[max(0.6vw,16px)] pt-[9vh]">
          <h2 id="cases-title" className="text-[clamp(2.6rem,5.87vw,10rem)] font-normal leading-[0.95] tracking-[-0.04em]">
            AI 티를 벗은 사이트들
          </h2>
          <p className="mt-[2.2vh] text-[clamp(13px,0.73vw,19px)] text-[#fafafa]/55">가상의 가게로 만든 예시입니다. 카드가 가운데로 오면 프리셋을 적용한 모습으로 바뀝니다.</p>
        </header>

        <ul className="relative flex-1 [perspective:1400px]">
          {CASES.map((c, i) => (
            <li
              key={c.name}
              ref={(el) => {
                cards.current[i] = el;
              }}
              aria-label={`${c.name}, ${c.preset} 프리셋, AI 티 점수 ${c.score[0]}점에서 ${c.score[1]}점으로 (예시)`}
              aria-current={i === at ? "true" : undefined}
              className="absolute left-1/2 top-1/2 aspect-[16/10] w-[clamp(17rem,40vw,58rem)] text-[clamp(10px,1.15vw,24px)] will-change-transform"
              style={{ transform: `translate(-50%, -50%) translateX(${i * 112}%)` }}
            >
              <div aria-hidden className="absolute inset-0 overflow-hidden rounded-md ">
                <MiniSite name={c.name} title={c.title} look={BEFORE} />
                <div
                  ref={(el) => {
                    fixes.current[i] = el;
                  }}
                  className="absolute inset-0"
                  style={{ clipPath: i === 0 ? "inset(0 0 0 0)" : "inset(0 100% 0 0)" }}
                >
                  <MiniSite name={c.name} title={c.title} look={c.look} />
                </div>
              </div>
            </li>
          ))}
          {/* 가운데 카드 틀과 십자 표시 */}
          <li aria-hidden className="pointer-events-none absolute left-1/2 top-1/2 z-20 aspect-[16/10] w-[clamp(18.5rem,43.5vw,63rem)] -translate-x-1/2 -translate-y-1/2 border border-white/20">
            {["-left-2 -top-2", "-right-2 -top-2", "-left-2 -bottom-2", "-right-2 -bottom-2"].map((pos) => (
              <span key={pos} className={`absolute ${pos} text-sm leading-none text-white/60`}>
                +
              </span>
            ))}
          </li>
        </ul>

        <div key={at} className="mx-auto mb-14 w-full max-w-6xl px-6 text-center animate-[fade_.5s_ease-out]">
          <p className="text-lg font-medium">{now.name}</p>
          <p className="mt-1 text-sm text-[#fafafa]/55">
            {now.kind}, {now.preset} 프리셋
          </p>
          <p className="mt-2 text-sm tabular-nums">
            AI 티 점수 <span className="text-[#fafafa]/55 line-through">{now.score[0]}</span> <span className="font-medium">{now.score[1]}</span>
          </p>
        </div>
      </div>
    </section>
  );
}
