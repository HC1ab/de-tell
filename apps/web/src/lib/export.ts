// 내보내기 화면(#46)의 규칙. 묶음 내용은 services/worker/worker/export.py와 같다.
import type { Restyle } from "./api.ts";

/** 원본 HTML에 넣는 한 줄 (export.py PATCH_LINK) */
export const PATCH_LINK = '<link rel="stylesheet" href="detell-patch.css" data-detell-patch>';

/** 추천 글꼴 풀의 라이선스. config/fonts.yaml pool과 같게 (export.test.ts가 확인) */
export const FONT_LICENSES: Record<string, { license: string; source: string }> = Object.fromEntries(
  [
    ["Gowun Batang", "specimen/Gowun+Batang"],
    ["Nanum Myeongjo", "specimen/Nanum+Myeongjo"],
    ["Hahmlet", "specimen/Hahmlet"],
    ["Song Myung", "specimen/Song+Myung"],
    ["Noto Serif KR", "noto/specimen/Noto+Serif+KR"],
    ["IBM Plex Sans KR", "specimen/IBM+Plex+Sans+KR"],
    ["Gothic A1", "specimen/Gothic+A1"],
    ["Nanum Gothic", "specimen/Nanum+Gothic"],
    ["Gowun Dodum", "specimen/Gowun+Dodum"],
    ["Black Han Sans", "specimen/Black+Han+Sans"],
    ["Do Hyeon", "specimen/Do+Hyeon"],
    ["Jua", "specimen/Jua"],
    ["Gaegu", "specimen/Gaegu"],
    ["Nanum Pen Script", "specimen/Nanum+Pen+Script"],
  ].map(([family, path]) => [family, { license: "OFL-1.1", source: `https://fonts.google.com/${path}` }]),
);

/** font-family 값의 첫 글꼴 이름 ('"Gowun Batang", serif' → Gowun Batang) */
export const firstFamily = (v: string) => v.split(",")[0].trim().replace(/^["']|["']$/g, "");

/** 이 안이 새로 쓰는 글꼴과 라이선스. 풀에 없는 글꼴은 license null (직접 확인 필요) */
export function usedFonts(r: Pick<Restyle, "token_plan" | "changes">): { family: string; license: string | null; source: string | null }[] {
  const values = [
    ...Object.entries(r.token_plan.tokens).flatMap(([role, v]) => (role.startsWith("font.") ? [v] : [])),
    ...r.changes.flatMap((c) => (c.property === "font-family" ? [c.after] : [])),
  ];
  const families = [...new Set(values.map(firstFamily).filter(Boolean))];
  return families.map((family) => ({ family, license: FONT_LICENSES[family]?.license ?? null, source: FONT_LICENSES[family]?.source ?? null }));
}

/** 묶음에 든 파일 (export.py _readme와 같은 설명) */
export function bundleFiles(kind: string, expired: boolean): { name: string; help: string }[] {
  return [
    { name: "detell-patch.css", help: "패치. 원본 스타일시트 뒤에 덮어씁니다" },
    { name: "tokens.json", help: "색·글꼴·모서리·그림자 값 (W3C 디자인 토큰). 다른 도구나 AI 빌더에 그대로 넘길 수 있습니다" },
    { name: "SKILL.md", help: "AI 빌더용 규칙 파일. 새 페이지를 만들 때 함께 넘기면 같은 스타일을 유지합니다" },
    { name: "DESIGN.md", help: "디자인 규칙과 바로 붙여 쓰는 CSS 변수" },
    { name: "README.md", help: "적용 방법" },
    { name: "detell-inline.json", help: "태그에 직접 적힌 스타일이라 패치로 못 덮는 값. 있을 때만 들어 있으며 README 안내대로 직접 고칩니다" },
    ...(expired
      ? []
      : kind === "zip"
        ? [{ name: "site/", help: "올리신 파일 그대로. 진입 HTML에만 패치 한 줄을 넣었습니다" }]
        : [{ name: "preview.html", help: "수집한 화면에 패치를 적용한 확인용 페이지 (실제 사이트 파일이 아닙니다)" }]),
  ];
}
