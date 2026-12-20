import Link from "next/link";
import { PRO_PRICE } from "@/lib/plan.ts";
import { ProCheckout } from "./pro-checkout";

// 요금제 (EXPERIENCE식: 큰 제목, 가는 세로선으로 나눈 3단). 랜딩의 구간(#pricing)과 /pricing 페이지가 함께 쓴다.
// 무료 월 3회는 PRD FR-24 기준. 진단·3안 비교는 무료, 고른 안 내보내기는 프로부터. 유료 요금은 정해지지 않아 예시로 표시한다.

const PLANS = [
  {
    name: "Free",
    price: "0원",
    unit: "",
    note: "PRD FR-24 기준",
    items: ["진단·3안 생성 월 3회", "전후 비교와 변경 내역", "원본은 24시간 뒤 자동 삭제"],
    cta: { href: "/start", label: "무료로 진단하기" },
  },
  {
    name: "Pro",
    price: PRO_PRICE,
    unit: "/ 월",
    note: "예시 가격",
    items: ["고른 안 내보내기 (HTML·디자인 토큰)", "진단·3안 생성 횟수 늘림", "참고 디자인 반영"],
    cta: null,
  },
  {
    name: "Team",
    price: "문의",
    unit: "",
    note: "예시",
    items: ["Pro의 모든 기능", "여러 사이트 함께 관리", "전후 비교 공유 링크 (30일 보관)", "팀원과 결과 함께 보기"],
    cta: { href: "/start", label: "진단부터 해 보기" },
  },
];

export function Pricing({ as: Tag = "section", id }: { as?: "section" | "div"; id?: string }) {
  return (
    <Tag id={id} aria-labelledby="pricing-title" className="relative px-[var(--gutter)] pb-[8vh] pt-[16vh]">
      <div className="flex items-start justify-between gap-8">
        <div>
          <h2 id="pricing-title" className="text-[clamp(2.6rem,5.87vw,10rem)] font-normal leading-[0.95] tracking-[-0.04em]">
            Pricing
          </h2>
          <p className="mt-[2.2vh] max-w-[52ch] text-[clamp(13px,0.73vw,19px)] text-[#fafafa]/55">
            진단과 3안 비교는 무료입니다. 고른 안을 내려받는 내보내기는 Pro 요금제부터 쓸 수 있습니다. 유료 요금은 아직 정해지지 않은 예시입니다.
          </p>
        </div>
        <p aria-hidden className="mt-[2vh] hidden items-start gap-[1vw] md:flex">
          <span className="mt-[1.9vw] h-px w-[12vw] bg-white/35" />
          <span className="text-[clamp(2rem,3.9vw,6.5rem)] leading-none tracking-[-0.06em]">03</span>
          <span className="text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-[#fafafa]/55">플랜</span>
        </p>
      </div>

      <ul className="mt-[7vh] grid gap-y-10 sm:grid-cols-3">
        {PLANS.map((p, i) => (
          <li key={p.name} className="flex min-h-[46vh] flex-col border-l border-white/20 px-[var(--cell)] pt-[1vh]">
            <p className={`text-[clamp(1.6rem,2.64vw,4.4rem)] leading-none tracking-[-0.045em] ${i === 0 ? "" : "text-[#fafafa]/55"}`}>{p.name}</p>
            <p className="mt-[3vh] text-[clamp(1.4rem,1.9vw,3.2rem)] tabular-nums leading-none tracking-[-0.04em]">
              {p.price}
              <span className="ml-2 text-[clamp(12px,0.7vw,17px)] tracking-normal text-[#fafafa]/55">{p.unit}</span>
            </p>
            <p className="mt-2 text-[clamp(11px,0.59vw,15px)] tracking-[0.08em] text-[#fafafa]/55">{p.note}</p>
            <ul className="mt-auto space-y-1.5 pt-[5vh] text-right text-[clamp(13px,0.88vw,22px)] leading-[1.4]">
              {p.items.map((it) => (
                <li key={it}>{it}</li>
              ))}
            </ul>
            {p.cta ? (
              <Link
                href={p.cta.href}
                className="mt-[3vh] self-end rounded-full border border-white/40 px-[1.1em] py-[0.45em] text-[clamp(12px,0.7vw,17px)] transition-colors hover:border-white"
              >
                {p.cta.label}
              </Link>
            ) : (
              <ProCheckout />
            )}
          </li>
        ))}
      </ul>
    </Tag>
  );
}
