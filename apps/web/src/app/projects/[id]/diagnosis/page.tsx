"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, type Diagnosis } from "@/lib/api.ts";
import { ErrorBox, LinkButton, PageTitle } from "@/components/ui";

// 진단 결과를 받아 오는 것까지만. 점수·하이라이트·수정 계획 화면은 #20에서.
export default function DiagnosisPage() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<Diagnosis | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    api.getDiagnosis(id).then(setData, (e) => setError(e instanceof ApiError ? e : new ApiError("UNKNOWN", String(e))));
  }, [id]);

  return (
    <>
      <PageTitle lead="점수는 AI 티 신호의 양이며 디자인 품질 점수가 아닙니다.">AI 티 진단</PageTitle>
      {error && <ErrorBox error={error} />}
      {!data && !error && <p className="text-sm text-ink/60">진단 결과를 불러오는 중…</p>}
      {data && (
        <div className="space-y-6">
          <p className="text-4xl font-semibold tabular-nums">
            {Math.round(data.total_score)}
            <span className="ml-2 text-base font-normal text-ink/60">/ 100 · 없앨 수 있는 점수 {Math.round(data.removable_score)}</span>
          </p>
          <ul className="divide-y divide-line border-y border-line">
            {data.signals
              .filter((s) => s.strength > 0)
              .map((s) => (
                <li key={s.id} className="py-3 text-sm">
                  <span className="font-medium">
                    {s.id} {s.name}
                  </span>
                  <span className="ml-2 text-ink/60">
                    {s.grade} · {s.score}점 · 요소 {s.target_count}개
                  </span>
                  <p className="mt-1 text-ink/70">{s.fix}</p>
                </li>
              ))}
          </ul>
          <LinkButton href={`/projects/${id}/direction`}>방향 고르기 →</LinkButton>
        </div>
      )}
    </>
  );
}
