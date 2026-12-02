import { Suspense } from "react";
import { StepNav } from "@/components/step-nav";

// 방향 고르기·3안 비교·내보내기: /start와 같은 랜딩 틀(검은 바탕·비단 배경·우측 위 메뉴) 안에서 단계 표시줄을 붙인다.
// 진단 화면은 (service) 틀(크림)에 그대로 있다. useParams가 요청 때만 풀리므로 Suspense가 필요하다 (cacheComponents).
export default function StageLayout({ children }: LayoutProps<"/projects/[id]">) {
  return (
    <main id="main" className="relative px-[var(--gutter)] pb-[12vh] pt-[clamp(110px,10vw,190px)]">
      <Suspense fallback={<p className="text-sm text-ink/55">불러오는 중…</p>}>
        <StepNav />
        {children}
      </Suspense>
    </main>
  );
}
