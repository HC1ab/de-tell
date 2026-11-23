import { Gaegu, Gowun_Batang, Inter } from "next/font/google";
import Link from "next/link";
import { Cases } from "@/components/landing/cases";
import { HowItWorks } from "@/components/landing/how-it-works";
import { MorphStage } from "@/components/landing/morph-stage";

// 랜딩에서만 쓰는 글꼴. Inter는 '고치기 전' AI 사이트의 기본 글꼴(S05)을 보여 주려고,
// Gowun Batang·Gaegu는 사례 카드의 프리셋 예시용 (config/fonts.yaml 무료 풀)
const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const batang = Gowun_Batang({ weight: ["400"], subsets: ["latin"], variable: "--font-batang", preload: false });
const gaegu = Gaegu({ weight: ["400"], subsets: ["latin"], variable: "--font-gaegu", preload: false });

export default function Landing() {
  return (
    <main id="main" className={`${inter.variable} ${batang.variable} ${gaegu.variable}`}>
      <h1 className="sr-only">de-tell: AI로 만든 티, 스타일만 덜어냅니다</h1>
      <MorphStage />
      <HowItWorks />
      <Cases />

      <section className="bg-paper px-6 pb-24 pt-32 text-ink">
        <div className="mx-auto max-w-6xl">
          <h2 className="max-w-3xl text-5xl font-light leading-[1.1] tracking-tight sm:text-7xl">
            내 사이트에 남은 AI 티,
            <br />
            지금 확인해 보세요
          </h2>
          <div className="mt-12 flex flex-wrap items-center gap-6">
            <Link href="/start" className="rounded-full bg-coral px-8 py-4 text-base font-medium text-ink transition-colors hover:bg-coral/85">
              내 사이트 진단하기
            </Link>
            <p className="max-w-sm text-sm text-ink/70">공개 URL이나 HTML zip이면 됩니다. 수집한 원본은 24시간 뒤 자동으로 삭제됩니다.</p>
          </div>
        </div>
        <footer className="mx-auto mt-32 flex max-w-6xl justify-between border-t border-line pt-6 text-sm text-ink/70">
          <span className="font-semibold text-ink">de-tell</span>
          <span>점수는 디자인 품질 점수가 아닙니다</span>
        </footer>
      </section>
    </main>
  );
}
