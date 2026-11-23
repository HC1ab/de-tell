import { Gaegu, Gowun_Batang, Inter, Montserrat } from "next/font/google";
import Link from "next/link";
import { LANDING_FONT } from "@/lib/landing.ts";
import { Cases } from "@/components/landing/cases";
import { HowItWorks } from "@/components/landing/how-it-works";
import { MorphStage } from "@/components/landing/morph-stage";
import { Silk } from "@/components/landing/silk";
import { SmoothScroll } from "@/components/landing/smooth-scroll";

// 랜딩에서만 쓰는 글꼴. Inter는 '고치기 전' AI 사이트의 기본 글꼴(S05)을 보여 주려고,
// Gowun Batang·Gaegu는 사례 카드의 프리셋 예시용 (config/fonts.yaml 무료 풀)
const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
// 랜딩 본문 글꼴 (레퍼런스: apekon.com). 한글은 IBM Plex Sans KR로 이어진다
const mont = Montserrat({ weight: ["300", "400", "500", "600"], subsets: ["latin"], variable: "--font-mont" });
const batang = Gowun_Batang({ weight: ["400"], subsets: ["latin"], variable: "--font-batang", preload: false });
const gaegu = Gaegu({ weight: ["400"], subsets: ["latin"], variable: "--font-gaegu", preload: false });

export default function Landing() {
  return (
    <main id="main" className={`${inter.variable} ${mont.variable} ${batang.variable} ${gaegu.variable} bg-black text-[#fafafa]`} style={{ fontFamily: LANDING_FONT }}>
      <SmoothScroll />
      <h1 className="sr-only">de-tell: AI로 만든 티, 스타일만 덜어냅니다</h1>
      <MorphStage />
      <HowItWorks />
      <Cases />

      <section className="relative overflow-hidden px-[max(0.6vw,16px)] pb-[3vh] pt-[18vh]">
        <Silk className="opacity-70" />
        <div className="relative">
          <h2 className="text-[clamp(2.6rem,5.87vw,10rem)] font-normal leading-[0.95] tracking-[-0.04em]">
            내 사이트에 남은 AI 티,
            <br />
            지금 확인해 보세요
          </h2>
          <div className="mt-[6vh] flex flex-wrap items-center gap-8">
            <Link
              href="/start"
              className="rounded-full bg-[#fafafa] px-[1.6em] py-[0.8em] text-[clamp(14px,0.85vw,20px)] font-medium text-black transition-opacity hover:opacity-85"
            >
              내 사이트 진단하기
            </Link>
            <p className="max-w-[40ch] text-[clamp(13px,0.73vw,19px)] text-[#fafafa]/55">
              공개 URL이나 HTML zip이면 됩니다. 수집한 원본은 24시간 뒤 자동으로 삭제됩니다.
            </p>
          </div>
        </div>
        <footer className="relative mt-[22vh] flex justify-between border-t border-white/15 pt-[1.6vh] text-[clamp(11px,0.59vw,15px)] tracking-[0.08em]">
          <span className="font-semibold">de-tell</span>
          <span className="text-[#fafafa]/55">점수는 디자인 품질 점수가 아닙니다</span>
        </footer>
      </section>
    </main>
  );
}
