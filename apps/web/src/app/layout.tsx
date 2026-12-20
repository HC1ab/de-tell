import type { Metadata } from "next";
import { IBM_Plex_Sans_KR } from "next/font/google";
import "./globals.css";

// 무료 글꼴 풀(config/fonts.yaml)의 글꼴. S05·S06 기본·템플릿 글꼴 목록에 없는 것으로 골랐다
const plex = IBM_Plex_Sans_KR({ weight: ["300", "400", "500", "600"], subsets: ["latin"], variable: "--font-plex" });

export const metadata: Metadata = {
  title: "de-tell",
  description: "AI로 만든 웹사이트의 AI 티를 진단하고, 문구는 그대로 둔 채 디자인을 새로 짭니다.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko" className={`${plex.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col font-sans">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:rounded-full focus:bg-surface focus:px-4 focus:py-2">
          본문으로 건너뛰기
        </a>
        {children}
      </body>
    </html>
  );
}
