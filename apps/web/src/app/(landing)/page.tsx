import Link from "next/link";
import { Cases } from "@/components/landing/cases";
import { HowItWorks } from "@/components/landing/how-it-works";
import { MorphStage } from "@/components/landing/morph-stage";
import { Pricing } from "@/components/landing/pricing";
import { Silk } from "@/components/landing/silk";

export default function Landing() {
  return (
    <main id="main">
      <h1 className="sr-only">de-tell: AI로 만든 티, 스타일만 덜어냅니다</h1>
      <MorphStage />
      <HowItWorks />
      <Cases />
      <Pricing id="pricing" />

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
