// 서비스 화면 공통 부품. 네이티브 요소를 그대로 써서 키보드 조작과 포커스 표시를 유지한다 (PRD 13절 접근성).
import Link from "next/link";
import type { ComponentProps } from "react";
import type { ApiError, Job } from "@/lib/api.ts";

const btn =
  "inline-flex items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50";
const variants = {
  primary: "bg-ink text-paper hover:bg-ink/85",
  secondary: "border border-line bg-paper text-ink hover:bg-muted",
};

type Variant = keyof typeof variants;

export function Button({ variant = "primary", className = "", ...props }: ComponentProps<"button"> & { variant?: Variant }) {
  return <button className={`${btn} ${variants[variant]} ${className}`} {...props} />;
}

export function LinkButton({ variant = "primary", className = "", ...props }: ComponentProps<typeof Link> & { variant?: Variant }) {
  return <Link className={`${btn} ${variants[variant]} ${className}`} {...props} />;
}

export function PageTitle({ children, lead }: { children: React.ReactNode; lead?: React.ReactNode }) {
  return (
    <header className="mb-8">
      <h1 className="text-2xl font-semibold tracking-tight">{children}</h1>
      {lead && <p className="mt-2 text-sm text-ink/70">{lead}</p>}
    </header>
  );
}

/** 작업 진행률. 화면 읽기 프로그램이 바뀐 단계를 읽도록 aria-live */
export function JobProgress({ job }: { job: Job | null }) {
  const percent = job?.progress?.percent ?? 0;
  const step = job?.progress?.step ?? (job?.status === "queued" ? "대기 중" : "준비 중");
  return (
    <div className="space-y-2" aria-live="polite">
      <div className="flex justify-between text-sm">
        <span>{step}</span>
        <span className="tabular-nums text-ink/60">{percent}%</span>
      </div>
      <div role="progressbar" aria-label={step} aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} className="h-2 overflow-hidden rounded-full bg-muted">
        <div className="h-full bg-ink transition-[width] duration-500" style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

/** children: 오류 아래에 붙일 다음 행동 (예: 'zip 파일 올리기' 버튼) */
export function ErrorBox({ error, children }: { error: ApiError; children?: React.ReactNode }) {
  return (
    <div role="alert" className="rounded-md border border-danger/40 bg-danger/5 p-4 text-sm">
      <p className="font-medium text-danger">{error.message}</p>
      {error.hint && <p className="mt-1 text-ink/80">{error.hint}</p>}
      {children && <div className="mt-3">{children}</div>}
    </div>
  );
}
