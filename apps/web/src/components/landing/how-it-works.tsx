"use client";

import { useRef, useState } from "react";
import { useSectionFrame } from "@/lib/use-section-frame.ts";
import { Silk } from "./silk";

// 두 번째 구간: de-tell을 쓰는 흐름 7단계 (PRD 5절). 레퍼런스(apekon.com Services 탭)의 구성을 분석해 새로 작성:
// 왼쪽은 고정된 큰 번호(세로로 쌓인 숫자 기둥을 굴림)와 눈금, 오른쪽은 가는 선으로 나눈 목록.
// 화면 가운데에 온 단계만 밝아지며 오른쪽으로 밀리고, 위에 흰 선이 늘어나고, 설명과 태그가 펼쳐진다.

const STEPS = [
  {
    name: "입력",
    title: "주소나 HTML 파일을 넣습니다",
    text: "공개 URL을 넣거나, 로그인 뒤에 있는 페이지는 HTML·CSS를 zip으로 올립니다. 수집한 원본은 24시간 뒤 지워집니다.",
    tags: ["공개 URL", "zip 업로드", "데스크톱·모바일 캡처"],
  },
  {
    name: "진단",
    title: "17가지 신호로 AI 티를 잽니다",
    text: "보라 그라데이션, 기본 글꼴, 가운데 히어로처럼 AI 도구의 기본값을 규칙으로 찾고, 근거가 된 요소를 화면에서 짚어 줍니다.",
    tags: ["신호 점수 0~100", "근거 하이라이트", "없앨 수 있는 점수"],
  },
  {
    name: "방향 고르기",
    title: "지킬 것은 잠그고, 방향을 고릅니다",
    text: "브랜드색과 요소를 잠그고, 색감·프리셋·참고 디자인 중에서 원하는 방향을 정합니다.",
    tags: ["색·요소 잠금", "색감 6종", "프리셋 6종", "참고 디자인"],
  },
  {
    name: "3안 생성",
    title: "배치는 그대로, 서로 다른 3안",
    text: "색·글꼴·모양만 바꾼 세 가지 안을 만듭니다. 결과는 CSS 패치라서 빼면 원본으로 돌아갑니다.",
    tags: ["보수적·균형·과감", "CSS 패치", "디자인 토큰"],
  },
  {
    name: "검증",
    title: "구조가 그대로인지 확인합니다",
    text: "보존 검증, 재진단, 새 클리셰 검사를 통과한 안만 보여 줍니다. 못 넘으면 고쳐서 다시 만듭니다.",
    tags: ["보존 검증", "재진단", "클리셰 검사", "참고 디자인 가드"],
  },
  {
    name: "비교·선택",
    title: "전후를 나란히 보고 고릅니다",
    text: "안마다 점수와 바뀐 항목을 보여 주고, 마음에 들지 않으면 방향 고르기로 돌아갑니다.",
    tags: ["전후 비교", "변경 내역", "점수 변화"],
  },
  {
    name: "내보내기",
    title: "고친 결과를 가져갑니다",
    text: "수정한 HTML, CSS 패치, 토큰 JSON으로 내려받아 내 사이트에 바로 씁니다.",
    tags: ["수정 HTML", "CSS 패치", "토큰 JSON"],
  },
];

const pad = (n: number) => String(n).padStart(2, "0");
// 레퍼런스와 같은 감속 곡선: 빠르게 출발해 길게 멈춘다
const EASE = "cubic-bezier(0.22, 1, 0.36, 1)";

export function HowItWorks() {
  const items = useRef<(HTMLLIElement | null)[]>([]);
  const [at, setAt] = useState(0);

  // 화면 가운데를 지난 마지막 단계가 활성 (매 프레임 위치만 읽고, 바뀔 때만 다시 그린다)
  const ref = useSectionFrame<HTMLElement>(() => {
    const mid = window.innerHeight * 0.5;
    let i = 0;
    items.current.forEach((el, k) => {
      if (el && el.getBoundingClientRect().top <= mid) i = k;
    });
    if (i !== at) setAt(i);
  });

  return (
    <section ref={ref} id="features" aria-labelledby="features-title" className="relative bg-black text-[#fafafa]">
      <Silk className="opacity-50" />
      <div className="relative px-[var(--gutter)] pb-[45vh] pt-[16vh]">
        <h2 id="features-title" className="text-[clamp(2.6rem,5.87vw,10rem)] font-normal leading-[0.95] tracking-[-0.04em]">
          이렇게 고칩니다
        </h2>
        <p className="mt-[2.2vh] max-w-[52ch] text-[clamp(13px,0.73vw,19px)] text-[#fafafa]/55">
          주소 하나로 시작해 고친 결과를 내려받기까지, 일곱 단계입니다.
        </p>

        <div className="mt-[10vh] grid md:grid-cols-[34%_minmax(0,1fr)]">
          {/* 왼쪽: 고정된 큰 번호와 눈금 */}
          <div aria-hidden className="hidden md:block">
            <div className="sticky top-[18vh]">
              <div className="flex items-start gap-[0.6vw]">
                <div className="h-[1em] overflow-hidden text-[clamp(6rem,12.5vw,22rem)] leading-none tracking-[-0.07em]">
                  <div style={{ transform: `translateY(${-at}em)`, transition: `transform 1s ${EASE}` }}>
                    {STEPS.map((_, k) => (
                      <span key={k} className="block h-[1em]">
                        {pad(k + 1)}
                      </span>
                    ))}
                  </div>
                </div>
                <span className="mt-[0.8vw] text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-[#fafafa]/55">/{pad(STEPS.length)}</span>
              </div>
              <div className="mt-[3vh] flex gap-[0.4vw]">
                {STEPS.map((_, k) => (
                  <span
                    key={k}
                    className="h-[2px] w-[clamp(16px,1.1vw,28px)]"
                    style={{ background: k <= at ? "#fafafa" : "rgba(250,250,250,.2)", transition: `background-color .6s ${EASE}` }}
                  />
                ))}
              </div>
              <p className="mt-[2vh] text-[clamp(11px,0.62vw,15px)] tracking-[0.08em] text-[#fafafa]/55">{STEPS[at].name}</p>
            </div>
          </div>

          {/* 오른쪽: 단계 목록 */}
          <ol>
            {STEPS.map((s, k) => {
              const on = k === at;
              return (
                <li
                  key={s.name}
                  ref={(el) => {
                    items.current[k] = el;
                  }}
                  aria-current={on ? "step" : undefined}
                  className="relative border-t-2 border-white/[.12] py-[clamp(28px,2.54vw,65px)]"
                >
                  <span
                    aria-hidden
                    className="absolute -top-[2px] left-0 h-[2px] w-full origin-left bg-[#fafafa]"
                    style={{ transform: `scaleX(${on ? 1 : 0})`, transition: `transform 1s ${EASE}` }}
                  />
                  <p className="text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-[#fafafa]/55">
                    {pad(k + 1)} <span className="ml-[0.6em]">{s.name}</span>
                  </p>
                  <h3
                    className="mt-[1.2vh] text-[clamp(1.5rem,1.96vw,3.2rem)] leading-[1.05] tracking-[-0.03em]"
                    style={{
                      opacity: on ? 1 : 0.18,
                      transform: `translateX(${on ? 1 : 0}em)`,
                      transition: `opacity .6s ${EASE}, transform 1s ${EASE}`,
                    }}
                  >
                    {s.title}
                  </h3>
                  {/* 펼침: 그리드 행 높이를 0 → 내용 높이로 */}
                  <div className="grid" style={{ gridTemplateRows: on ? "1fr" : "0fr", transition: `grid-template-rows .9s ${EASE}` }}>
                    <div className="min-h-0 overflow-hidden">
                      <div
                        className="flex flex-col gap-6 pt-[3vh] sm:flex-row sm:items-start sm:justify-between"
                        style={{ opacity: on ? 1 : 0, transition: `opacity .6s ${EASE} ${on ? ".15s" : "0s"}` }}
                      >
                        <p className="max-w-[34ch] text-[clamp(14px,0.88vw,22px)] leading-[1.6] text-[#fafafa]/75">{s.text}</p>
                        <ul className="text-[clamp(13px,0.73vw,19px)] leading-[1.5] sm:text-right">
                          {s.tags.map((t) => (
                            <li key={t}>{t}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </div>
                </li>
              );
            })}
          </ol>
        </div>
      </div>
    </section>
  );
}
