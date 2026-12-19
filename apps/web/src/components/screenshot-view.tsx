"use client";

import { useEffect, useRef, useState } from "react";
import type { Box } from "@/lib/diagnosis.ts";
import { PhoneFrame } from "./phone-frame";

/**
 * 전체 페이지 스크린샷 위에 근거 요소 상자를 그린다. 상자가 바뀌면 첫 상자가 보이게 스크롤한다.
 * src가 바뀌면 부모가 key로 다시 만든다 (원본 크기를 새로 읽기 위해).
 * shortcut: 스크린샷 1px = CSS 1px로 본다 (수집기 device scale factor 1). 배율을 바꾸면 트리의 doc_width로 환산할 것.
 */
export function ScreenshotView({
  src,
  alt,
  boxes,
  label,
  marks = [],
  onPick,
  follow = true,
  phone = false,
}: {
  src: string;
  alt: string;
  boxes: Box[];
  label: string;
  /** 잠근 요소처럼 함께 보여 줄 상자 (네이비 점선, 어두운 화면에서도 보이게 크림 테두리) */
  marks?: Box[];
  /** 스크린샷을 누른 곳의 문서 좌표 (요소 잠금 #32) */
  onPick?: (pt: { x: number; y: number }) => void;
  /** 상자가 바뀌면 첫 상자로 스크롤할지. 사용자가 직접 누르는 화면에서는 끈다 */
  follow?: boolean;
  /** 모바일 스크린샷을 아이폰 모양 프레임 안에서 보여 줌 */
  phone?: boolean;
}) {
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const [failed, setFailed] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const img = useRef<HTMLImageElement>(null);

  useEffect(() => {
    const el = scroller.current;
    const first = boxes[0];
    if (!follow || !el || !img.current || !size || !first) return;
    const scale = img.current.clientWidth / size.w;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollTo({ top: Math.max(0, (first.y + first.h / 2) * scale - el.clientHeight / 2), behavior: reduce ? "auto" : "smooth" });
  }, [boxes, size, follow]);

  if (failed)
    return (
      <p className="rounded-2xl border border-line bg-surface p-6 text-sm text-ink/70">
        스크린샷을 불러오지 못했습니다. 원본은 24시간 뒤 삭제되니, 시간이 지났다면 다시 수집해 주세요.
      </p>
    );

  const pct = (v: number, of: number) => `${(v / of) * 100}%`;
  return (
    <Scroller phone={phone} scroller={scroller}>
      <div
        className={`relative ${onPick ? "cursor-crosshair" : ""}`}
        onClick={
          onPick &&
          ((e) => {
            if (!size) return;
            const r = e.currentTarget.getBoundingClientRect();
            const scale = size.w / r.width;
            onPick({ x: (e.clientX - r.left) * scale, y: (e.clientY - r.top) * scale });
          })
        }
      >
        {/* eslint-disable-next-line @next/next/no-img-element -- API가 주는 원본 파일이라 최적화 대상이 아님 */}
        <img
          ref={img}
          src={src}
          alt={alt}
          className="block h-auto w-full"
          onLoad={(e) => setSize({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })}
          onError={() => setFailed(true)}
        />
        {size &&
          marks.map((b, i) => (
            <div
              key={`m${i}`}
              aria-hidden
              className="pointer-events-none absolute rounded-sm border-2 border-dashed border-ink bg-paper/25 outline-2 outline-paper"
              style={{ left: pct(b.x, size.w), top: pct(b.y, size.h), width: pct(b.w, size.w), height: pct(b.h, size.h) }}
            />
          ))}
        {size &&
          boxes.map((b, i) => (
            <div
              key={i}
              aria-hidden
              className="pointer-events-none absolute rounded-sm outline-2 outline-coral bg-coral/20"
              style={{ left: pct(b.x, size.w), top: pct(b.y, size.h), width: pct(b.w, size.w), height: pct(b.h, size.h) }}
            >
              {i === 0 && (
                <span className="absolute left-0 top-0 whitespace-nowrap rounded-br-md bg-coral px-1.5 py-0.5 text-[11px] font-medium text-[#14213d]">
                  {label}
                </span>
              )}
            </div>
          ))}
      </div>
    </Scroller>
  );
}

/** 스크린샷 스크롤 상자. phone이면 폰 화면이 곧 스크롤 상자다. 관성 스크롤(Lenis)이 가로채지 않게 data-lenis-prevent */
export function Scroller({
  phone,
  scroller,
  children,
}: {
  phone: boolean;
  scroller?: React.Ref<HTMLDivElement>;
  children: React.ReactNode;
}) {
  return phone ? (
    <PhoneFrame>
      <div ref={scroller} data-lenis-prevent className="h-full overflow-y-auto overscroll-contain bg-muted [scrollbar-width:none]">
        {children}
      </div>
    </PhoneFrame>
  ) : (
    <div ref={scroller} data-lenis-prevent className="max-h-[75vh] overflow-auto rounded-2xl border border-line bg-muted">
      {children}
    </div>
  );
}
