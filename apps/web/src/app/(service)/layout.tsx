import Link from "next/link";

// 서비스 화면(입력·진단·방향 고르기…) 공통 틀. 랜딩(/)은 화면 전체를 쓰므로 이 틀 밖에 있다.
export default function ServiceLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <header>
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 pt-6">
          <Link href="/" className="text-lg font-semibold tracking-tight">
            de-tell
          </Link>
          {process.env.NEXT_PUBLIC_MOCK === "1" && (
            <span className="rounded-full border border-line px-3 py-1 text-xs text-ink/70">목업 데이터</span>
          )}
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-6 pb-16 pt-10">
        {children}
      </main>
    </>
  );
}
