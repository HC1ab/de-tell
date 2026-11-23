"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { NO_REFERENCE, ReferencePanel, type ReferenceChoice } from "@/components/reference-panel";
import { LinkButton, PageTitle } from "@/components/ui";

// 방향 고르기 (PRD 5절 3단계). 잠금은 #32, 색감·프리셋·생성 버튼은 #33에서 이 화면에 더한다.
export default function DirectionPage() {
  const { id } = useParams<{ id: string }>();
  const [reference, setReference] = useState<ReferenceChoice>(NO_REFERENCE);

  return (
    <>
      <PageTitle lead="잠금·색감·프리셋은 다음 작업(#32·#33)에서 이 화면에 더합니다.">방향 고르기</PageTitle>
      <ReferencePanel projectId={id} value={reference} onChange={setReference} />
      <div className="mt-10 flex gap-3">
        <LinkButton variant="secondary" href={`/projects/${id}/diagnosis`}>
          이전: AI 티 진단
        </LinkButton>
        <LinkButton variant="accent" href={`/projects/${id}/compare`}>
          다음: 3안 비교
        </LinkButton>
      </div>
    </>
  );
}
