import { Suspense } from "react";
import { StepNav } from "@/components/step-nav";

// 단계 화면(진단·방향 고르기·3안 비교·내보내기): /start와 같은 랜딩 틀(검은 바탕·비단 배경·우측 위 메뉴) 안에서 단계 표시줄을 붙인다.
// useParams가 요청 때만 풀리므로 Suspense가 필요하다 (cacheComponents).
export default function StageLayout({ children }: LayoutProps<"/projects/[id]">) {
  return (
    <main id="main" className="relative px-[var(--gutter)] pb-[12vh] pt-[clamp(110px,10vw,190px)]">
      {process.env.NEXT_PUBLIC_MOCK === "1" && (
        <p className="mb-3 text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-ink/55">목업 데이터</p>
      )}
      <Suspense fallback={<p className="text-sm text-ink/55">불러오는 중…</p>}>
        <StepNav />
        {children}
      </Suspense>
    </main>
  );
}
