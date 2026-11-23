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

export const stepHref = (projectId: string, slug: string) => (slug ? `/projects/${projectId}/${slug}` : "/");

export function StepNav() {
  const { id } = useParams<{ id: string }>();
  const current = usePathname().split("/")[3] ?? "";
  const at = STEPS.findIndex((s) => s.slug === current);

  return (
    <nav aria-label="진행 단계" className="mb-10">
      <ol className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
        {STEPS.map((s, i) => (
          <li key={s.slug} className="flex items-center gap-2">
            <span aria-hidden className={`grid size-6 place-items-center rounded-full text-xs ${i <= at ? "bg-ink text-paper" : "bg-muted text-ink/60"}`}>
              {i + 1}
            </span>
            <Link
              href={stepHref(id, s.slug)}
              aria-current={i === at ? "step" : undefined}
              className={i === at ? "font-semibold" : "text-ink/60 hover:text-ink"}
            >
              {s.label}
            </Link>
          </li>
        ))}
      </ol>
    </nav>
  );
}
