"use client";

import { useParams } from "next/navigation";
import { LinkButton, PageTitle } from "./ui";
import { STEPS, stepHref } from "./step-nav";

/** 아직 만들지 않은 단계 화면. 흐름 이동만 된다 */
export function Placeholder({ slug, issue }: { slug: (typeof STEPS)[number]["slug"]; issue: number }) {
  const { id } = useParams<{ id: string }>();
  const i = STEPS.findIndex((s) => s.slug === slug);
  const prev = STEPS[i - 1];
  const next = STEPS[i + 1];
  return (
    <>
      <PageTitle lead={`이 화면은 #${issue}에서 만듭니다.`}>{STEPS[i].label}</PageTitle>
      <div className="flex gap-3">
        <LinkButton variant="secondary" href={stepHref(id, prev.slug)}>
          ← {prev.label}
        </LinkButton>
        {next && <LinkButton href={stepHref(id, next.slug)}>{next.label} →</LinkButton>}
      </div>
    </>
  );
}
