/**
 * 모바일 스크린샷을 담는 아이폰 모양 프레임 (시뮬레이터처럼). 그림 파일 없이 CSS로만 그린다.
 * 화면 비율은 수집기의 모바일 뷰포트 390×844 (collector/schema.py MOBILE)와 같다.
 * children은 화면을 꽉 채우는 스크롤 상자: 페이지가 화면 맨 위부터 나오고 아일랜드가 그 위에 뜬다.
 */
export function PhoneFrame({ children }: { children: React.ReactNode }) {
  const button = "absolute w-[3px] bg-[#3a3a3c]";
  return (
    <div className="relative mx-auto w-[320px] max-w-full">
      {/* 측면 버튼: 왼쪽 동작·음량 위·아래, 오른쪽 전원 */}
      <span aria-hidden className={`${button} -left-[2px] top-[17%] h-[4%] rounded-l-sm`} />
      <span aria-hidden className={`${button} -left-[2px] top-[24%] h-[7.5%] rounded-l-sm`} />
      <span aria-hidden className={`${button} -left-[2px] top-[33%] h-[7.5%] rounded-l-sm`} />
      <span aria-hidden className={`${button} -right-[2px] top-[27%] h-[11%] rounded-r-sm`} />

      <div className="rounded-[54px] bg-[#2c2c2e] p-[3px] shadow-[0_40px_90px_-30px_rgba(0,0,0,0.9)] ring-1 ring-white/15">
        <div className="rounded-[51px] bg-black p-[11px]">
          <div className="relative aspect-[390/844] overflow-hidden rounded-[40px] bg-white">
            <div className="h-full">{children}</div>
            {/* 다이내믹 아일랜드: 실제 폰처럼 화면 위에 떠 있고 주변으로 페이지가 보인다. 어두운 페이지에서도 보이게 옅은 테두리와 카메라 렌즈 */}
            <span
              aria-hidden
              className="pointer-events-none absolute left-1/2 top-[1.2%] z-10 flex h-[4.1%] w-[32%] -translate-x-1/2 items-center justify-end rounded-full bg-black pr-[5%] ring-1 ring-white/10"
            >
              <span className="size-[9px] rounded-full bg-[#141a2e] ring-1 ring-white/15" />
            </span>
            {/* 홈 표시줄: 어떤 화면 색 위에서도 보이게 반전 */}
            <span
              aria-hidden
              className="pointer-events-none absolute bottom-[0.9%] left-1/2 z-10 h-[5px] w-[35%] -translate-x-1/2 rounded-full bg-white mix-blend-difference"
            />
          </div>
        </div>
      </div>
    </div>
  );
}

