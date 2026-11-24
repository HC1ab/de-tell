import type { Metadata } from "next";
import { IBM_Plex_Sans_KR } from "next/font/google";
import Link from "next/link";
import "./globals.css";

// 무료 글꼴 풀(config/fonts.yaml)의 글꼴. S05·S06 기본·템플릿 글꼴 목록에 없는 것으로 골랐다
const plex = IBM_Plex_Sans_KR({ weight: ["300", "400", "500", "600"], subsets: ["latin"], variable: "--font-plex" });

export const metadata: Metadata = {
  title: "de-tell",
  description: "AI로 만든 웹사이트의 틀은 그대로 두고, AI 티 나는 스타일만 고칩니다.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko" className={`${plex.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:rounded-full focus:bg-surface focus:px-4 focus:py-2">
          본문으로 건너뛰기
        </a>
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
      </body>
    </html>
  );
}
