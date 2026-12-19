// 랜딩 틀 안의 단계 화면(방향 고르기·3안 비교·내보내기) 머리말과 구획. 요금제 구간·/start의 큰 제목과 가는 세로선을 그대로 쓴다.

/** 큰 제목 + 회색 설명, 오른쪽에 '— 03 / 05 단계' 표시 (요금제의 '— 03 플랜'과 같은 모양) */
export function StageTitle({ children, lead, step }: { children: React.ReactNode; lead?: React.ReactNode; step: number }) {
  return (
    <header className="mb-[7vh] flex items-start justify-between gap-8">
      <div>
        <h1 className="text-[clamp(2.6rem,5.87vw,10rem)] font-normal leading-[0.95] tracking-[-0.04em]">{children}</h1>
        {lead && <p className="mt-[2.2vh] max-w-[60ch] text-[clamp(13px,0.73vw,19px)] leading-relaxed text-ink/55">{lead}</p>}
      </div>
      <p aria-hidden className="mt-[2vh] hidden items-start gap-[1vw] md:flex">
        <span className="mt-[1.9vw] h-px w-[12vw] bg-ink/35" />
        <span className="text-[clamp(2rem,3.9vw,6.5rem)] leading-none tracking-[-0.06em]">{String(step).padStart(2, "0")}</span>
        <span className="text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-ink/55">/ 05 단계</span>
      </p>
    </header>
  );
}

/** 위 가로선으로 나눈 구획: 왼쪽에 번호·이름·설명, 오른쪽 세로선 안에 내용 */
export function StageSection({
  id,
  n,
  title,
  optional = false,
  lead,
  children,
}: {
  id: string;
  n?: string;
  title: string;
  optional?: boolean;
  lead?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="grid gap-y-6 border-t border-line pt-[4vh] lg:grid-cols-[minmax(0,1fr)_minmax(0,2.6fr)]">
      <header className="lg:pr-[var(--cell)]">
        {n && <p className="text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-ink/55">{n}</p>}
        <h2 id={id} className="mt-2 text-[clamp(1.6rem,2.64vw,4.4rem)] leading-none tracking-[-0.045em]">
          {title}
          {optional && <span className="ml-2 align-middle text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-ink/55">선택</span>}
        </h2>
        {lead && <p className="mt-[2vh] max-w-[40ch] text-[clamp(13px,0.73vw,19px)] leading-relaxed text-ink/55">{lead}</p>}
      </header>
      <div className="min-w-0 space-y-8 lg:border-l lg:border-line lg:pl-[var(--cell)]">{children}</div>
    </section>
  );
}
