"use client";

import { useRef, useState } from "react";
import { curve, ease, seg, snap } from "@/lib/landing.ts";
import { useSectionFrame } from "@/lib/use-section-frame.ts";

// 세 번째 구간: 사례 캐러셀 (레퍼런스: pivenilya.com). 위치는 스크롤을 관성 있게 따라가고 카드마다 가운데에서 멈춘다.
// 카드가 가운데로 오면 AI 티 나는 원본이 다시 디자인한 모습으로 바뀐다.
// 실제 사이트를 진단하고 다시 디자인한 결과다 (그림은 public/cases/, 첫 화면 16:10). 두 장이 더 들어올 예정이다.

const CASES: { name: string; url: string; kind: string; direction: string; img: string; after: string; score: [number, number] }[] = [
  { name: "wAIl Street Simulator", url: "waii-street.lovable.app", kind: "주식 투자 게임", direction: "3안", img: "wall-before", after: "wall-after", score: [17, 3] },
  { name: "상위 1% GPT 프롬프트", url: "prompt-flip-box.lovable.app", kind: "프롬프트 모음", direction: "3안", img: "prompt-before", after: "prompt-after", score: [36.3, 6.2] },
  { name: "운세클릭", url: "unseclick.com", kind: "사주·운세 서비스", direction: "에디토리얼", img: "unse-before", after: "unse-editorial", score: [20, 3] },
  { name: "운세클릭", url: "unseclick.com", kind: "사주·운세 서비스", direction: "레트로 포스터", img: "unse-before", after: "unse-retro", score: [20, 3.9] },
];

const shot = "absolute inset-0 size-full object-cover object-top";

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
    <section ref={ref} id="cases" aria-labelledby="cases-title" className="relative h-[520vh] text-[#fafafa]">
      <div className="sticky top-0 flex h-svh flex-col overflow-hidden">
        <header className="w-full px-[var(--gutter)] pt-[9vh]">
          <h2 id="cases-title" className="text-[clamp(2.6rem,5.87vw,10rem)] font-normal leading-[0.95] tracking-[-0.04em]">
            Sites that lost the AI look
          </h2>
          <p className="mt-[2.2vh] text-[clamp(13px,0.73vw,19px)] text-[#fafafa]/55">실제 사이트를 진단하고 다시 디자인한 결과입니다. 카드가 가운데로 오면 고친 모습으로 바뀝니다.</p>
        </header>

        <ul className="relative flex-1 [perspective:1400px]">
          {CASES.map((c, i) => (
            <li
              key={c.after}
              ref={(el) => {
                cards.current[i] = el;
              }}
              aria-label={`${c.name}, ${c.direction}, AI 티 점수 ${c.score[0]}점에서 ${c.score[1]}점으로`}
              aria-current={i === at ? "true" : undefined}
              className="absolute left-1/2 top-1/2 aspect-[16/10] w-[clamp(17rem,40vw,58rem)] text-[clamp(10px,1.15vw,24px)] will-change-transform"
              style={{ transform: `translate(-50%, -50%) translateX(${i * 112}%)` }}
            >
              <div aria-hidden className="absolute inset-0 overflow-hidden rounded-md ">
                {/* eslint-disable-next-line @next/next/no-img-element -- 잘라 둔 정적 그림 */}
                <img src={`/cases/${c.img}.jpg`} alt="" loading="lazy" className={shot} />
                <div
                  ref={(el) => {
                    fixes.current[i] = el;
                  }}
                  className="absolute inset-0"
                  style={{ clipPath: i === 0 ? "inset(0 0 0 0)" : "inset(0 100% 0 0)" }}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element -- 위와 같음 */}
                  <img src={`/cases/${c.after}.jpg`} alt="" loading="lazy" className={shot} />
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
            {now.kind}, {now.url} · {now.direction}
          </p>
          <p className="mt-2 text-sm tabular-nums">
            AI 티 점수 <span className="text-[#fafafa]/55 line-through">{now.score[0]}</span> <span className="font-medium">{now.score[1]}</span>
          </p>
        </div>
      </div>
    </section>
  );
}
