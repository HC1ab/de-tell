"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { TIMELINE } from "@/lib/landing.ts";
import { scrollToSection } from "./smooth-scroll";

// 우측 위 메뉴 (레퍼런스: apekon.com의 세로로 쌓인 메뉴). 누르면 랜딩의 해당 구간으로 부드럽게 이동한다.
// 다른 페이지(/start, /pricing)에서는 랜딩의 그 구간 주소(/#id)로 간다.
export const SECTIONS = [
  { id: "features", label: "기능" },
  { id: "pricing", label: "요금제" },
  { id: "cases", label: "고객 사례" },
] as const;

export function LandingNav() {
  const path = usePathname();
  const onLanding = path === "/";
  // 랜딩 첫 화면은 '고치기 전' 가상의 사이트가 자기 메뉴를 갖고 있어서, 고친 화면이 드러날 때부터 보인다
  const [shown, setShown] = useState(!onLanding);

  useEffect(() => {
    if (!onLanding) return;
    const morph = document.getElementById("morph");
    const check = () => {
      if (!morph) return setShown(true);
      const r = morph.getBoundingClientRect();
      const span = r.height - window.innerHeight;
      setShown(-r.top >= span * TIMELINE.reveal[0]);
    };
    check();
    window.addEventListener("scroll", check, { passive: true });
    window.addEventListener("resize", check);
    return () => {
      window.removeEventListener("scroll", check);
      window.removeEventListener("resize", check);
    };
  }, [onLanding]);

  const link = "transition-opacity hover:opacity-60";
  return (
    <header
      className={`fixed inset-x-0 top-0 z-50 flex items-start justify-between px-[max(0.6vw,16px)] pt-[2vh] text-[#fafafa] mix-blend-difference transition-opacity duration-500 ${
        shown ? "opacity-100" : "pointer-events-none opacity-0"
      }`}
    >
      <Link href="/" className="text-[clamp(16px,1.25vw,30px)] font-semibold tracking-[-0.03em]">
        de-tell
      </Link>
      <nav aria-label="랜딩 메뉴" className="flex flex-col items-end gap-[0.55em] text-[clamp(12px,0.66vw,16px)] tracking-[0.08em]">
        {SECTIONS.map((s) =>
          onLanding ? (
            <a
              key={s.id}
              href={`#${s.id}`}
              className={link}
              onClick={(e) => {
                e.preventDefault();
                scrollToSection(s.id);
              }}
            >
              {s.label}
            </a>
          ) : (
            <Link key={s.id} href={`/#${s.id}`} className={link}>
              {s.label}
            </Link>
          ),
        )}
        <Link href="/start" className="mt-[0.2em] rounded-full border border-current px-[0.9em] py-[0.35em] transition-opacity hover:opacity-60">
          진단 시작
        </Link>
      </nav>
    </header>
  );
}
