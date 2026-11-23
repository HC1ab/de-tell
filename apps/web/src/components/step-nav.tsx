"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";

// PRD 5절 사용자 흐름. 생성·검증(4·5단계)은 3안 비교 화면에서 진행 상태로 보여 준다.
export const STEPS = [
  { slug: "", label: "입력" },
  { slug: "diagnosis", label: "AI 티 진단" },
  { slug: "direction", label: "방향 고르기" },
  { slug: "compare", label: "3안 비교" },
  { slug: "export", label: "내보내기" },
] as const;

export const stepHref = (projectId: string, slug: string) => (slug ? `/projects/${projectId}/${slug}` : "/start");

export function StepNav() {
  const { id } = useParams<{ id: string }>();
  const current = usePathname().split("/")[3] ?? "";
  const at = STEPS.findIndex((s) => s.slug === current);

  return (
    <nav aria-label="진행 단계" className="relative mb-12 overflow-x-auto">
      <ol className="inline-flex gap-1 rounded-full border border-line bg-surface p-1 text-sm">
        {STEPS.map((s, i) => {
          const here = i === at;
          return (
            <li key={s.slug}>
              <Link
                href={stepHref(id, s.slug)}
                aria-current={here ? "step" : undefined}
                className={`flex items-center gap-2 whitespace-nowrap rounded-full px-3 py-1.5 transition-colors sm:px-4 ${
                  here ? "bg-ink text-paper" : i < at ? "text-ink hover:bg-muted" : "text-ink/70 hover:bg-muted hover:text-ink"
                }`}
              >
                {here && <span aria-hidden className="size-1.5 rounded-full bg-coral" />}
                <span className="sr-only">{i + 1}단계 </span>
                {s.label}
              </Link>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
