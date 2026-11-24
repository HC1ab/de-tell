import { Gaegu, Gowun_Batang, Inter, Montserrat } from "next/font/google";
import type { CSSProperties } from "react";
import { Background } from "@/components/landing/background";
import { LandingNav } from "@/components/landing/landing-nav";
import { SmoothScroll } from "@/components/landing/smooth-scroll";
import { LANDING_FONT } from "@/lib/landing.ts";

// 랜딩(/)·입력(/start)·요금제(/pricing) 공통 틀: 검은 바탕, Montserrat(한글은 IBM Plex Sans KR), 관성 스크롤, 우측 위 메뉴.
// Inter는 '고치기 전' AI 사이트의 기본 글꼴(S05) 예시, Gowun Batang·Gaegu는 사례 카드의 프리셋 예시 (config/fonts.yaml 무료 풀)
const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const mont = Montserrat({ weight: ["300", "400", "500", "600"], subsets: ["latin"], variable: "--font-mont" });
const batang = Gowun_Batang({ weight: ["400"], subsets: ["latin"], variable: "--font-batang", preload: false });
const gaegu = Gaegu({ weight: ["400"], subsets: ["latin"], variable: "--font-gaegu", preload: false });

export default function LandingLayout({ children }: { children: React.ReactNode }) {
  return (
    <div
      className={`${inter.variable} ${mont.variable} ${batang.variable} ${gaegu.variable} theme-dark isolate min-h-full bg-black text-[#fafafa]`}
      style={
        {
          fontFamily: LANDING_FONT,
          // 좌우 여백: 화면 가장자리(gutter)와 세로선으로 나눈 칸의 안쪽(cell). 폰 24px ~ 2560px 화면 104px
          "--gutter": "clamp(24px, 4.5vw, 104px)",
          "--cell": "clamp(20px, 2.6vw, 60px)",
        } as CSSProperties
      }
    >
      <SmoothScroll />
      <Background />
      <LandingNav />
      {children}
    </div>
  );
}
