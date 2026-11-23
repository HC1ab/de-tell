"use client";

import { useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { bell, ease, lerp, scanState, seg, shards, SIGNALS, TIMELINE, type SignalTarget } from "@/lib/landing.ts";
import { useScrollProgress } from "@/lib/use-scroll-progress.ts";

// 첫 구간: AI가 만든 듯한 사이트(가상의 Synthra)를 진단하고, 확대·물결 뒤 섬광과 함께
// 같은 배치에 스타일만 바뀐 화면이 드러난다.

const C = {
  night: "#0c0a1f",
  paper: "#f4ede0",
  surface: "#fbf8f2",
  line: "#d4d0ca",
  ink: "#14213d",
  inkSoft: "#4b5468",
  coral: "#ff6b5b",
  violet: "#7c3aed",
  indigo: "#4f46e5",
  lilac: "#c4b5fd",
  white: "#ffffff",
};

const CARDS = [
  { icon: "🚀", title: "빠른 속도", text: "클릭 한 번으로 모든 작업을 몇 초 만에 끝냅니다." },
  { icon: "🔒", title: "강력한 보안", text: "엔터프라이즈급 보안으로 데이터를 안전하게 지킵니다." },
  { icon: "⚡", title: "간편한 통합", text: "100개 이상의 도구와 바로 연결됩니다." },
];

/** 원본은 가운데 정렬(S09), 고친 모습은 왼쪽 정렬 */
const align = (k: number): CSSProperties => (k < 0.5 ? { marginInline: "auto", textAlign: "center", width: "fit-content" } : {});

/**
 * 가상의 사이트. k=0이면 AI 티 나는 원본, k=1이면 de-tell로 스타일만 고친 모습 (배치·문구는 같다).
 * found에 든 신호는 코랄 상자로 짚는다.
 */
function MockSite({ k, found, boxOpacity = 0 }: { k: number; found?: Set<SignalTarget>; boxOpacity?: number }) {
  const after = k > 0.5;
  const mark = (target: SignalTarget, children: ReactNode, className = "") => {
    const s = SIGNALS.find((x) => x.target === target)!;
    return (
      <div className={`relative ${className}`}>
        {children}
        {found && (
          <span
            className="pointer-events-none absolute -inset-2 rounded-md outline-2 outline-coral transition-opacity duration-300"
            style={{ opacity: found.has(target) ? boxOpacity : 0 }}
          >
            <span className="absolute -top-6 left-0 whitespace-nowrap rounded-sm bg-coral px-1.5 py-0.5 text-[11px] font-medium text-ink">
              {s.id} {s.name}
            </span>
          </span>
        )}
      </div>
    );
  };

  return (
    <div className="absolute inset-0" style={{ background: after ? C.paper : C.night, fontFamily: after ? "var(--font-plex)" : "var(--font-inter)" }}>
      {!after && (
        <div
          className="absolute inset-0"
          style={{
            background: `radial-gradient(60% 55% at 50% 0%, ${C.violet}cc, transparent 70%), radial-gradient(45% 50% at 85% 60%, #db2777aa, transparent 70%), radial-gradient(50% 50% at 10% 80%, ${C.indigo}aa, transparent 70%)`,
          }}
        />
      )}
      {mark("hero", null, "absolute inset-8")}

      <div className="relative mx-auto flex h-full max-w-6xl flex-col px-6">
        <nav className="flex items-center justify-between py-6 text-sm" style={{ color: after ? C.ink : C.white }}>
          <span className="flex items-center gap-2 font-semibold">
            <span
              className="grid size-7 place-items-center text-xs text-white"
              style={{ background: after ? C.ink : `linear-gradient(135deg, ${C.violet}, ${C.indigo})`, borderRadius: after ? 2 : 8 }}
            >
              ✦
            </span>
            Synthra
          </span>
          <span className="hidden gap-8 opacity-80 sm:flex">
            <span>기능</span>
            <span>요금제</span>
            <span>고객 사례</span>
          </span>
          <span className="rounded-full border px-4 py-1.5" style={{ borderColor: after ? "rgba(20,33,61,.35)" : "rgba(165,180,252,.5)" }}>
            로그인
          </span>
        </nav>

        <div className="flex flex-1 flex-col justify-center gap-6 pb-[18vh] sm:pb-[22vh]">
          <div style={align(k)}>
            {mark(
              "badge",
              <span
                className="inline-flex items-center gap-1.5 text-sm"
                style={
                  after
                    ? { color: C.inkSoft }
                    : { padding: "4px 12px", borderRadius: 999, border: "1px solid rgba(167,139,250,.5)", background: "rgba(139,92,246,.18)", color: "#ddd6fe" }
                }
              >
                <span style={{ filter: after ? "grayscale(1)" : undefined }}>✨</span> 새로운 AI 기능 출시
              </span>,
            )}
          </div>

          {mark(
            "title",
            <h2
              className="text-[clamp(2.4rem,7vw,5.25rem)] leading-[1.08] tracking-tight"
              style={
                after
                  ? { fontWeight: 300, color: C.ink }
                  : {
                      fontWeight: 700,
                      backgroundImage: "linear-gradient(90deg, #a78bfa, #f0abfc 50%, #818cf8)",
                      WebkitBackgroundClip: "text",
                      backgroundClip: "text",
                      color: "transparent",
                    }
              }
            >
              <span className="block" style={align(k)}>
                AI로 비즈니스를
              </span>
              <span className="block" style={align(k)}>
                혁신하세요
              </span>
            </h2>,
          )}

          <p className="text-base sm:text-lg" style={{ ...align(k), color: after ? C.inkSoft : C.lilac }}>
            더 빠르게, 더 스마트하게. 몇 분 만에 모든 것을 자동화하세요.
          </p>

          <div className="flex gap-3" style={align(k)}>
            {mark(
              "cta",
              <span
                className="inline-flex rounded-full px-6 py-3 text-sm font-medium"
                style={
                  after
                    ? { background: C.coral, color: C.ink }
                    : { background: `linear-gradient(90deg, ${C.violet}, ${C.indigo})`, color: C.white, boxShadow: "0 0 40px rgba(124,58,237,.6)" }
                }
              >
                무료로 시작하기{after ? "" : " →"}
              </span>,
            )}
            <span
              className="inline-flex rounded-full border px-6 py-3 text-sm"
              style={{ borderColor: after ? "rgba(20,33,61,.3)" : "rgba(255,255,255,.3)", color: after ? C.ink : C.white }}
            >
              데모 보기
            </span>
          </div>

          {mark(
            "cards",
            <div className="mt-4 grid grid-cols-3 gap-3 sm:gap-4">
              {CARDS.map((c) => (
                <div
                  key={c.title}
                  className="p-3 sm:p-5"
                  style={
                    after
                      ? { background: C.surface, border: `1px solid ${C.line}`, borderRadius: 6 }
                      : {
                          background: "rgba(255,255,255,.06)",
                          border: "1px solid rgba(255,255,255,.14)",
                          borderRadius: 24,
                          backdropFilter: "blur(14px)",
                          boxShadow: "0 0 30px rgba(124,58,237,.25)",
                        }
                  }
                >
                  <span className="text-xl sm:text-2xl" style={{ filter: after ? "grayscale(1)" : undefined }}>
                    {c.icon}
                  </span>
                  <p className="mt-2 text-sm font-medium sm:text-base" style={{ color: after ? C.ink : C.white }}>
                    {c.title}
                  </p>
                  <p className="mt-1 hidden text-sm sm:block" style={{ color: after ? C.inkSoft : C.lilac }}>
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

const SHARD_W = 1600;
const SHARD_H = 1000;

export function MorphStage() {
  const [ref, p] = useScrollProgress<HTMLElement>();
  const [reduce] = useState(() => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const { found, score } = scanState(p);

  const zoom = ease(seg(p, ...TIMELINE.zoom));
  const burst = seg(p, ...TIMELINE.burst);
  const reveal = ease(seg(p, ...TIMELINE.reveal));
  const radius = lerp(-0.12, 1.2, burst);
  const flash = bell(seg(p, TIMELINE.burst[0] + 0.05, TIMELINE.reveal[1])) * 0.85;
  const boxOpacity = 1 - seg(p, TIMELINE.zoom[0], TIMELINE.zoom[0] + 0.06);

  // 조각 2천여 개는 한 번만 만들고, 퍼지는 반지름은 CSS 변수(--r) 하나로 넘긴다
  const pieces = useMemo(
    () =>
      shards(SHARD_W, SHARD_H).map((s, i) => (
        <polygon key={i} points={s.points} style={{ opacity: `clamp(0, calc((var(--r) - ${s.t.toFixed(3)}) * 14), 1)` }} />
      )),
    [],
  );

  const phase =
    p < TIMELINE.scan[0]
      ? "AI로 만든 듯한 첫 화면"
      : p < TIMELINE.scan[1]
        ? `진단 중: 신호 ${found.size}개 발견`
        : p < TIMELINE.zoom[0]
          ? `신호 ${SIGNALS.length}개를 찾았습니다`
          : p < TIMELINE.reveal[1]
            ? "스타일만 바꾸는 중"
            : "배치는 그대로, 스타일만 바꿨습니다";

  return (
    <section ref={ref} aria-label="AI 티가 나는 사이트가 스타일만 바뀌는 예시" className="relative h-[460vh]">
      <div className="sticky top-0 h-svh overflow-hidden" style={{ background: C.night }}>
        <svg aria-hidden className="absolute size-0">
          <filter id="ai-wave">
            <feTurbulence type="fractalNoise" baseFrequency={`0.003 ${(0.01 + 0.025 * zoom).toFixed(4)}`} numOctaves={2} seed={7} />
            <feDisplacementMap in="SourceGraphic" scale={(140 * zoom).toFixed(1)} xChannelSelector="R" yChannelSelector="G" />
          </filter>
        </svg>

        {/* 원본: 확대되며 물결친다 */}
        <div
          aria-hidden
          className="absolute inset-0 origin-center"
          style={{
            transform: `scale(${lerp(1, 2.1, zoom)})`,
            filter: zoom > 0.01 && !reduce ? "url(#ai-wave)" : undefined,
            opacity: 1 - reveal,
          }}
        >
          <MockSite k={0} found={found} boxOpacity={boxOpacity} />
        </div>

        {/* 가운데서 퍼지는 크림색 삼각형 조각 */}
        <svg
          aria-hidden
          viewBox={`0 0 ${SHARD_W} ${SHARD_H}`}
          preserveAspectRatio="xMidYMid slice"
          className="absolute inset-0 size-full"
          fill={C.paper}
          stroke={C.paper}
          strokeWidth={0.6}
          style={{ ["--r" as string]: radius, display: burst > 0 ? undefined : "none" }}
        >
          {pieces}
        </svg>

        {/* 섬광 */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0"
          style={{ opacity: flash, background: "radial-gradient(circle at 50% 50%, #ffffff 0%, #fffaf1 45%, rgba(255,250,241,0) 75%)" }}
        />

        {/* 고친 모습: 같은 배치 */}
        <div aria-hidden className="absolute inset-0" style={{ opacity: reveal, transform: `scale(${lerp(1.06, 1, reveal)})` }}>
          <MockSite k={1} />
        </div>

        {/* de-tell 진행 패널 */}
        <div className="absolute bottom-4 right-4 w-[15.5rem] rounded-2xl bg-ink p-4 text-paper sm:bottom-6 sm:right-6">
          <div className="flex items-baseline justify-between">
            <span className="text-sm font-semibold tracking-tight">de-tell</span>
            <span className="text-xs text-paper/70">예시</span>
          </div>
          <p className="mt-3 text-xs text-paper/70">AI 티 점수</p>
          <p className="text-4xl font-light tabular-nums tracking-tight">
            {score}
            <span className="ml-1 text-sm text-paper/70">/ 100</span>
          </p>
          <p className="mt-2 text-sm">{phase}</p>
          <div className="mt-3 h-1 overflow-hidden rounded-full bg-paper/15">
            <div className="h-full rounded-full bg-coral" style={{ width: `${p * 100}%` }} />
          </div>
          {p < 0.03 && <p className="mt-3 text-xs text-paper/70">아래로 스크롤하면 고쳐 봅니다</p>}
        </div>
        <p className="sr-only">
          보라 그라데이션과 가운데 정렬 제목, 알약 배지, 글래스 카드로 된 가상의 사이트에서 AI 티 신호 {SIGNALS.length}개를 찾은 뒤, 배치와
          문구는 그대로 두고 색·글꼴·모양만 바꾼 모습으로 바뀌는 예시입니다.
        </p>
      </div>
    </section>
  );
}
