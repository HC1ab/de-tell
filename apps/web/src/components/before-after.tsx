"use client";

import { useState } from "react";
import { Scroller } from "./screenshot-view";

/**
 * 전후 비교 슬라이더 (#45). 수정 후 그림을 수정 전 그림 위에 겹친다: 나누는 선 왼쪽은 수정 전, 오른쪽은 수정 후.
 * 키보드로는 아래 range 입력으로 움직인다. 전체 페이지 스크린샷이라 세로로 스크롤한다.
 * 레이아웃을 새로 짜면 전후 그림 길이가 달라서, 두 그림을 한 칸에 겹쳐 더 긴 쪽 높이를 쓴다.
 */
export function BeforeAfter({ before, after, alt, phone = false }: { before: string; after: string; alt: string; phone?: boolean }) {
  const [split, setSplit] = useState(50);
  const [failed, setFailed] = useState(false);

  if (failed)
    return (
      <p className="rounded-2xl border border-line bg-surface p-6 text-sm text-ink/70">
        미리보기를 불러오지 못했습니다. 결과 파일은 원본과 함께 24시간 뒤 삭제되니, 시간이 지났다면 다시 수집해 주세요.
      </p>
    );

  return (
    <div className="space-y-3">
      <Scroller phone={phone}>
        <div className="relative grid">
          {/* eslint-disable-next-line @next/next/no-img-element -- API가 주는 결과 파일이라 최적화 대상이 아님 */}
          <img src={before} alt={`수정 전: ${alt}`} className="block h-auto w-full self-start [grid-area:1/1]" onError={() => setFailed(true)} />
          <div className="self-start [grid-area:1/1]" style={{ clipPath: `inset(0 0 0 ${split}%)` }}>
            {/* eslint-disable-next-line @next/next/no-img-element -- 위와 같음 */}
            <img src={after} alt={`수정 후: ${alt}`} className="block h-auto w-full" onError={() => setFailed(true)} />
          </div>
          <div aria-hidden className="pointer-events-none absolute inset-y-0 w-0.5 bg-coral" style={{ left: `${split}%` }} />
          <span aria-hidden className="absolute left-2 top-2 rounded-full bg-ink px-2 py-0.5 text-[11px] font-medium text-paper">
            수정 전
          </span>
          <span aria-hidden className="absolute right-2 top-2 rounded-full bg-coral px-2 py-0.5 text-[11px] font-medium text-[#14213d]">
            수정 후
          </span>
        </div>
      </Scroller>
      <div className={`flex items-center gap-3 text-xs text-ink/70 ${phone ? "mx-auto w-[320px] max-w-full" : ""}`}>
        <button type="button" onClick={() => setSplit(100)} className="rounded-full px-2 py-0.5 hover:bg-muted hover:text-ink">
          수정 전
        </button>
        <input
          type="range"
          min={0}
          max={100}
          value={split}
          onChange={(e) => setSplit(Number(e.target.value))}
          aria-label="전후 나누는 위치 (선 왼쪽이 수정 전, 오른쪽이 수정 후)"
          aria-valuetext={`수정 전 ${split}%, 수정 후 ${100 - split}%`}
          className="flex-1 accent-ink"
        />
        <button type="button" onClick={() => setSplit(0)} className="rounded-full px-2 py-0.5 hover:bg-muted hover:text-ink">
          수정 후
        </button>
      </div>
    </div>
  );
}
