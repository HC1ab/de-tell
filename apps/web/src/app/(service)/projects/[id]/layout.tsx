import { Suspense } from "react";
import { StepNav } from "@/components/step-nav";

// 프로젝트 id는 요청 때만 알 수 있어 useParams가 멈춘다. cacheComponents에서는 Suspense가 필요하다.
export default function ProjectLayout({ children }: LayoutProps<"/projects/[id]">) {
  return (
    <Suspense fallback={<p className="text-sm text-ink/70">불러오는 중…</p>}>
      <StepNav />
      {children}
    </Suspense>
  );
}
