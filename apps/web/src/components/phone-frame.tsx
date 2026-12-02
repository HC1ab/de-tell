/**
 * 모바일 스크린샷을 담는 아이폰 모양 프레임 (시뮬레이터처럼). 그림 파일 없이 CSS로만 그린다.
 * 화면 비율은 수집기의 모바일 뷰포트 390×844 (collector/schema.py MOBILE)와 같다.
 * children은 화면을 꽉 채우는 스크롤 상자: 아일랜드 자리 아래에서 페이지가 스크롤된다.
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
          <div className="relative flex aspect-[390/844] flex-col overflow-hidden rounded-[40px] bg-white">
            {/* 상태 표시줄 자리: 수집한 스크린샷에는 이 영역이 없어서 비워 두고 아일랜드만 얹는다 */}
            <div aria-hidden className="shrink-0 basis-[5.6%] bg-black" />
            <div className="min-h-0 flex-1">{children}</div>
            {/* 다이내믹 아일랜드 (상태 표시줄 가운데). 검은 상태 표시줄에 묻히지 않게 옅은 테두리와 카메라 렌즈 */}
            <span
              aria-hidden
              className="pointer-events-none absolute left-1/2 top-[1.2%] flex h-[4.1%] w-[32%] -translate-x-1/2 items-center justify-end rounded-full bg-black pr-[5%] ring-1 ring-white/10"
            >
              <span className="size-[9px] rounded-full bg-[#141a2e] ring-1 ring-white/15" />
            </span>
            {/* 홈 표시줄: 어떤 화면 색 위에서도 보이게 반전 */}
            <span
              aria-hidden
              className="pointer-events-none absolute bottom-[0.9%] left-1/2 h-[5px] w-[35%] -translate-x-1/2 rounded-full bg-white mix-blend-difference"
            />
          </div>
        </div>
      </div>
    </div>
  );
}

