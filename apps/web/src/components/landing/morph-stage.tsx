"use client";

import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { createBurst } from "@/lib/burst-gl.ts";
import { ease, LANDING_FONT, lerp, scanState, seg, SIGNALS, TIMELINE, type SignalTarget } from "@/lib/landing.ts";
import { useSectionFrame } from "@/lib/use-section-frame.ts";
import { Silk } from "./silk";

// 첫 구간: de-tell 소개를 AI 템플릿 모양으로 쓴 화면을 진단하고, 확대·물결 뒤 섬광과 함께
// 같은 문구가 새로 짠 디자인으로 드러난다. 카드 문구가 곧 de-tell의 강점이다.

const C = {
  night: "#0c0a1f",
  violet: "#7c3aed",
  indigo: "#4f46e5",
  lilac: "#c4b5fd",
};

// 원본과 고친 모습이 같은 문구를 쓴다 (de-tell은 문구를 바꾸지 않는다)
const NAV = ["기능", "요금제", "고객 사례"];
const BADGE = "AI 티 신호 17가지로 진단";
// 고치기 전(보라색) 제목은 한국어 그대로 둔다
const BEFORE_TITLE = ["AI로 만든 사이트,", "사람이 만든 듯이"];
// 고친 뒤 제목: 줄마다 [앞, 강조, 뒤]. 강조는 세리프 기울임에 흐르는 코랄 그라데이션
const TITLE: [string, string, string][] = [
  ["Made by ", "AI", "."],
  ["Feels ", "Human", "."],
];
const titleLine = ([a, em, b]: [string, string, string], emStyle: CSSProperties) => (
  <>
    {a}
    <em className="not-italic" style={emStyle}>
      {em}
    </em>
    {b}
  </>
);
const AFTER_EM: CSSProperties = {
  fontFamily: "var(--font-batang), serif",
  fontStyle: "italic",
  letterSpacing: "-0.02em",
  paddingRight: "0.08em", // 기울인 끝 글자가 잘리지 않게
  backgroundImage: "linear-gradient(100deg, #ff6b5b, #ffb36b 30%, #ff6b5b 55%, #e0457b 80%, #ff6b5b)",
  backgroundSize: "200% 100%",
  WebkitBackgroundClip: "text",
  backgroundClip: "text",
  color: "transparent",
  animation: "shine 6s linear infinite",
};
const SUB = "문구는 한 글자도 그대로 두고, AI 티가 나는 디자인만 새로 짭니다.";
const CTA = "내 사이트 진단하기";
const DEMO = "고객 사례 보기";

const CARDS = [
  { icon: "🔍", title: "근거 있는 진단", text: "17가지 신호로 재고, 근거가 된 요소를 화면에서 짚어 줍니다." },
  { icon: "✍️", title: "문구는 그대로", text: "글은 한 글자도 바꾸지 않고 디자인만 새로 짭니다." },
  { icon: "✅", title: "검증한 안만", text: "고친 결과를 다시 진단해 AI 티가 남은 안은 걸러 냅니다." },
];

/** 원본은 가운데 정렬 (S09) */
const center: CSSProperties = { marginInline: "auto", textAlign: "center", width: "fit-content" };

/** 고치기 전: AI 템플릿 모양의 소개 화면. found에 든 신호는 코랄 상자로 짚는다 */
function BeforeSite({ found }: { found: Set<SignalTarget> }) {
  const mark = (target: SignalTarget, children: ReactNode, className = "") => {
    const s = SIGNALS.find((x) => x.target === target)!;
    return (
      <div className={`relative ${className}`}>
        {children}
        <span
          className="pointer-events-none absolute -inset-2 rounded-md outline-2 outline-coral transition-opacity duration-300"
          style={{ opacity: found.has(target) ? "var(--box, 1)" : 0 }}
        >
          <span className="absolute -top-6 left-0 whitespace-nowrap rounded-sm bg-coral px-1.5 py-0.5 text-[11px] font-medium text-[#14213d]">
            {s.id} {s.name}
          </span>
        </span>
      </div>
    );
  };

  return (
    <div className="absolute inset-0" style={{ background: C.night, fontFamily: "var(--font-inter)" }}>
      <div
        className="absolute inset-0"
        style={{
          background: `radial-gradient(60% 55% at 50% 0%, ${C.violet}cc, transparent 70%), radial-gradient(45% 50% at 85% 60%, #db2777aa, transparent 70%), radial-gradient(50% 50% at 10% 80%, ${C.indigo}aa, transparent 70%)`,
        }}
      />
      {mark("hero", null, "absolute inset-8")}

      <div className="relative mx-auto flex h-full max-w-6xl flex-col px-6">
        <nav className="flex items-center justify-between py-6 text-sm text-white">
          <span className="flex items-center gap-2 font-semibold">
            <span
              className="grid size-7 place-items-center rounded-lg text-xs text-white"
              style={{ background: `linear-gradient(135deg, ${C.violet}, ${C.indigo})` }}
            >
              ✦
            </span>
            de-tell
          </span>
          <span className="hidden gap-8 opacity-80 sm:flex">
            {NAV.map((n) => (
              <span key={n}>{n}</span>
            ))}
          </span>
          <span className="rounded-full border border-[#a5b4fc80] px-4 py-1.5">로그인</span>
        </nav>

        <div className="flex flex-1 flex-col justify-center gap-6 pb-[18vh] sm:pb-[22vh]">
          <div style={center}>
            {mark(
              "badge",
              <span
                className="inline-flex items-center gap-1.5 rounded-full border border-[#a78bfa80] bg-[#8b5cf62e] px-3 py-1 text-sm"
                style={{ color: "#ddd6fe" }}
              >
                ✨ {BADGE}
              </span>,
            )}
          </div>

          {mark(
            "title",
            <h2
              className="text-[clamp(2.4rem,7vw,5.25rem)] font-bold leading-[1.08] tracking-tight"
              style={{
                backgroundImage: "linear-gradient(90deg, #a78bfa, #f0abfc 50%, #818cf8)",
                WebkitBackgroundClip: "text",
                backgroundClip: "text",
                color: "transparent",
              }}
            >
              {BEFORE_TITLE.map((line) => (
                <span key={line} className="block" style={center}>
                  {line}
                </span>
              ))}
            </h2>,
          )}

          <p className="text-base sm:text-lg" style={{ ...center, color: C.lilac }}>
            {SUB}
          </p>

          <div className="flex gap-3" style={center}>
            {mark(
              "cta",
              <span
                className="inline-flex rounded-full px-6 py-3 text-sm font-medium text-white"
                style={{ background: `linear-gradient(90deg, ${C.violet}, ${C.indigo})`, boxShadow: "0 0 40px rgba(124,58,237,.6)" }}
              >
                {CTA} →
              </span>,
            )}
            <span className="inline-flex rounded-full border border-white/30 px-6 py-3 text-sm text-white">{DEMO}</span>
          </div>

          {mark(
            "cards",
            <div className="mt-4 grid grid-cols-3 gap-3 sm:gap-4">
              {CARDS.map((c) => (
                <div
                  key={c.title}
                  className="rounded-3xl border border-white/15 bg-white/[.06] p-3 shadow-[0_0_30px_rgba(124,58,237,.25)] backdrop-blur-md sm:p-5"
                >
                  <span className="text-xl sm:text-2xl">{c.icon}</span>
                  <p className="mt-2 text-sm font-medium text-white sm:text-base">{c.title}</p>
                  <p className="mt-1 hidden text-sm sm:block" style={{ color: C.lilac }}>
                    {c.text}
                  </p>
                </div>
              ))}
            </div>,
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * 고친 뒤: 같은 문구로 디자인을 새로 짠 모습 (레퍼런스: apekon.com EXPERIENCE).
 * 검은 바탕에 흰 비단 물결, 왼쪽 위 큰 제목, 오른쪽 위 카운터, 가는 세로선으로 나눈 3단.
 */
function AfterSite({ bright, tone }: { bright: () => number; tone: "light" | "dark" }) {
  const light = tone === "light";
  return (
    <div
      className="absolute inset-0 bg-[var(--bg)] text-[var(--fg)]"
      style={
        {
          fontFamily: LANDING_FONT,
          "--bg": light ? "#ffffff" : "#000000",
          "--fg": light ? "#111111" : "#fafafa",
          "--mute": light ? "rgba(17,17,17,.5)" : "rgba(250,250,250,.55)",
          "--rule": light ? "rgba(17,17,17,.18)" : "rgba(255,255,255,.2)",
        } as CSSProperties
      }
    >
      <Silk bright={bright} invert={light} />
      <div className="relative flex h-full flex-col px-[var(--gutter)] pb-[2.4vh] pt-[2vh]">
        {/* 메뉴 자리: 진짜 메뉴(LandingNav)가 이 위치에 겹쳐 보인다 */}
        <div aria-hidden className="h-[clamp(84px,7.5vw,150px)]" />

        <div className="flex items-start justify-between gap-8">
          <div>
            <h2 className="text-[clamp(2.6rem,5.87vw,10rem)] font-normal leading-[0.95] tracking-[-0.04em]">
              {TITLE.map((line) => (
                <span key={line.join("")} className="block">
                  {titleLine(line, AFTER_EM)}
                </span>
              ))}
            </h2>
            <p className="mt-[2.2vh] text-[clamp(13px,0.73vw,19px)] text-[var(--mute)]">{SUB}</p>
          </div>
          <div aria-hidden className="mt-[4vh] hidden items-start gap-[1vw] md:flex">
            <span className="mt-[1.9vw] h-px w-[12vw] bg-[var(--rule)]" />
            <span className="text-[clamp(2rem,3.9vw,6.5rem)] leading-none tracking-[-0.06em]">01</span>
            <span className="text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-[var(--mute)]">/03</span>
          </div>
        </div>

        <div className="mt-[3vh] grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)] sm:grid-cols-[12%_repeat(3,minmax(0,1fr))]">
          <div className="hidden flex-col justify-center gap-3 sm:flex">
            <span className="flex items-center gap-[0.8vw] text-[clamp(12px,0.75vw,18px)]">
              <svg aria-hidden viewBox="0 0 40 16" className="w-[clamp(28px,2.4vw,56px)]" fill="none" stroke="currentColor" strokeWidth="1">
                <path d="M0 8h38M31 1l7 7-7 7" />
              </svg>
            </span>
            <span className="text-[clamp(12px,0.7vw,17px)]">{CTA}</span>
            <span className="text-[clamp(12px,0.7vw,17px)] text-[var(--mute)]">{DEMO}</span>
          </div>
          {CARDS.map((c, i) => (
            <div key={c.title} className={`flex-col border-l border-[var(--rule)] px-[var(--cell)] pb-[2vh] pt-[2.5vh] ${i === 0 ? "flex" : "hidden sm:flex"}`}>
              <p
                className={`text-[clamp(1.6rem,2.64vw,4.4rem)] leading-none tracking-[-0.045em] ${i === 0 ? "" : "text-[var(--mute)]"}`}
              >
                {c.title}
              </p>
              <p className="mt-auto max-w-[22ch] self-end text-right text-[clamp(12px,0.88vw,22px)] leading-[1.4] tracking-[-0.01em]">
                {c.text}
              </p>
            </div>
          ))}
        </div>

        <p className="mt-[1.6vh] text-[clamp(11px,0.59vw,15px)] tracking-[0.08em]">
          <span className="mr-[0.8em] text-[var(--mute)]">01</span>
          {BADGE}
        </p>
      </div>
    </div>
  );
}

const PHASES = {
  idle: "AI로 만든 듯한 첫 화면",
  done: `신호 ${SIGNALS.length}개를 찾았습니다`,
  fixing: "디자인을 새로 짜는 중",
  fixed: "문구는 그대로, 디자인은 새로",
};

export function MorphStage() {
  const stage = useRef<HTMLDivElement>(null);
  const before = useRef<HTMLDivElement>(null);
  const after = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const scoreEl = useRef<HTMLSpanElement>(null);
  const bar = useRef<HTMLDivElement>(null);
  const hint = useRef<HTMLParagraphElement>(null);
  const gl = useRef<ReturnType<typeof createBurst>>(null);
  const glIdle = useRef(false);
  const revealRef = useRef(0);
  const white = useRef<HTMLDivElement>(null);
  const whiteRef = useRef(0);
  // 가끔만 바뀌는 값만 React 상태로 (찾은 신호 수, 단계 문구)
  const [count, setCount] = useState(0);
  const [phase, setPhase] = useState(PHASES.idle);

  useEffect(() => {
    try {
      gl.current = canvas.current ? createBurst(canvas.current) : null;
    } catch {
      gl.current = null; // 셰이더를 못 쓰면 조각·물결 없이 투명도만으로 넘어간다
    }
    return () => gl.current?.destroy();
  }, []);

  const ref = useSectionFrame<HTMLElement>((p, ms) => {
    const { found, score } = scanState(p);
    const wave = seg(p, ...TIMELINE.zoom); // 구가 커지는 속도는 셰이더에서 가속
    const zoom = ease(wave);
    const burst = seg(p, ...TIMELINE.burst);
    const reveal = ease(seg(p, ...TIMELINE.reveal));

    stage.current?.style.setProperty("--box", String(1 - seg(p, TIMELINE.zoom[0], TIMELINE.zoom[0] + 0.06)));
    if (before.current) {
      before.current.style.transform = `scale(${lerp(1, 1.25, zoom)})`;
      before.current.style.visibility = burst > 0.02 ? "hidden" : "visible";
    }
    whiteRef.current = burst > 0 && reveal < 1 ? 1 : 0;
    if (white.current) white.current.style.opacity = String(whiteRef.current);
    revealRef.current = reveal;
    if (after.current) {
      after.current.style.opacity = String(reveal);
      after.current.style.transform = `scale(${lerp(1.04, 1, reveal)})`;
    }
    // 효과가 없는 구간에서는 GPU를 쉬게 한다
    const active = wave > 0 && burst < 1;
    if (gl.current && (active || !glIdle.current)) {
      gl.current.render({ uWave: active ? wave : 0, uBurst: active ? burst : 0, uTime: ms });
      glIdle.current = !active;
    }

    if (scoreEl.current) scoreEl.current.textContent = String(score);
    if (bar.current) bar.current.style.transform = `scaleX(${p})`;
    if (hint.current) hint.current.style.opacity = String(1 - seg(p, 0, 0.03));
    if (found.size !== count) setCount(found.size);
    const next =
      p < TIMELINE.scan[0]
        ? PHASES.idle
        : p < TIMELINE.scan[1]
          ? `진단 중: 신호 ${found.size}개 발견`
          : p < TIMELINE.zoom[0]
            ? PHASES.done
            : p < TIMELINE.reveal[1]
              ? PHASES.fixing
              : PHASES.fixed;
    if (next !== phase) setPhase(next);
  });

  const found = new Set(SIGNALS.slice(0, count).map((s) => s.target));

  return (
    <section ref={ref} id="morph" aria-label="AI 티가 나는 사이트를 같은 문구로 다시 디자인하는 예시" className="relative h-[460vh]">
      <div ref={stage} className="sticky top-0 h-svh overflow-hidden" style={{ background: C.night }}>
        {/* 원본: 확대된다 (위치·크기만 바꿔 GPU 합성으로 처리) */}
        <div ref={before} aria-hidden className="absolute inset-0 origin-center will-change-transform">
          <BeforeSite found={found} />
        </div>

        {/* 삼각형이 떠난 틈으로 보이는 흰 화면 (구가 화면을 다 덮은 뒤에 켠다) */}
        <div ref={white} aria-hidden className="absolute inset-0 opacity-0">
          <AfterSite bright={() => whiteRef.current} tone="light" />
        </div>

        {/* 삼각형 철망 구 → 삼각형 면이 떠나는 고리 (WebGL 셰이더) */}
        <canvas ref={canvas} aria-hidden className="pointer-events-none absolute inset-0 size-full" />

        {/* 고친 모습: 같은 문구 */}
        <div ref={after} aria-hidden className="absolute inset-0 opacity-0 will-change-transform">
          <AfterSite bright={() => revealRef.current} tone="dark" />
        </div>

        {/* de-tell 진행 패널 */}
        <div className="absolute bottom-4 right-4 w-[15.5rem] rounded-2xl border border-white/15 bg-[#0d0d0e] p-4 text-[#fafafa] sm:bottom-6 sm:right-6" style={{ fontFamily: LANDING_FONT }}>
          <div className="flex items-baseline justify-between">
            <span className="text-sm font-semibold tracking-tight">de-tell</span>
            <span className="text-xs text-[#fafafa]/60">예시</span>
          </div>
          <p className="mt-3 text-xs text-[#fafafa]/60">AI 티 점수</p>
          <p className="text-4xl font-light tabular-nums tracking-tight">
            <span ref={scoreEl}>0</span>
            <span className="ml-1 text-sm text-[#fafafa]/60">/ 100</span>
          </p>
          <p className="mt-2 text-sm">{phase}</p>
          <div className="mt-3 h-1 overflow-hidden rounded-full bg-white/15">
            <div ref={bar} className="h-full origin-left scale-x-0 rounded-full bg-coral" />
          </div>
          <p ref={hint} className="mt-3 text-xs text-[#fafafa]/60">
            아래로 스크롤하면 고쳐 봅니다
          </p>
        </div>
        <p className="sr-only">
          보라 그라데이션과 가운데 정렬 제목, 알약 배지, 글래스 카드로 된 de-tell 소개 화면에서 AI 티 신호 {SIGNALS.length}개를 찾은 뒤,
          문구는 그대로 두고 디자인을 새로 짠 모습으로 바뀌는 예시입니다.
        </p>
      </div>
    </section>
  );
}
