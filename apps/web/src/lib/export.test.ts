import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { bundleFiles, FONT_LICENSES, firstFamily, PATCH_LINK, usedFonts } from "./export.ts";

const repo = new URL("../../../../", import.meta.url);

test("글꼴 라이선스 표가 config/fonts.yaml pool과 같다", () => {
  const yaml = readFileSync(new URL("config/fonts.yaml", repo), "utf8");
  const pool = yaml.slice(yaml.indexOf("\npool:"), yaml.indexOf("\nknown:"));
  // 항목마다 필드를 이름으로 찾는다 (weights·width 같은 줄이 늘어도 깨지지 않게)
  const entries = pool
    .split(/\n\s+- family: /)
    .slice(1)
    .map((b) => {
      const get = (k: string) => b.match(new RegExp(`\\n\\s+${k}: (.+)`))?.[1].trim();
      return [b.split("\n")[0].trim(), get("license"), get("source")];
    });
  assert.ok(entries.length > 0);
  assert.deepEqual(
    entries,
    Object.entries(FONT_LICENSES).map(([f, v]) => [f, v.license, v.source]),
  );
});

test("패치 한 줄이 서버 export.py PATCH_LINK와 같다", () => {
  const py = readFileSync(new URL("services/worker/worker/export.py", repo), "utf8");
  assert.ok(py.includes(`PATCH_LINK = b'${PATCH_LINK}\\n'`));
});

test("새로 쓰는 글꼴: 토큰과 font-family 변경에서 첫 이름만, 풀에 없으면 license null", () => {
  assert.equal(firstFamily('"Gowun Batang", serif'), "Gowun Batang");
  const r = {
    token_plan: { label: "bold", probability: 0.2, tokens: { "font.heading": "Black Han Sans, sans-serif", "color.primary": "#000000" }, causes: {} },
    changes: [
      { cause_type: "signal", cause_id: "S05", selector: "body", property: "font-family", before: "Inter", after: "'Black Han Sans', sans-serif" },
      { cause_type: "signal", cause_id: "S05", selector: "p", property: "font-family", before: "Inter", after: "Pretendard, sans-serif" },
    ],
  };
  assert.deepEqual(usedFonts(r), [
    { family: "Black Han Sans", license: "OFL-1.1", source: "https://fonts.google.com/specimen/Black+Han+Sans" },
    { family: "Pretendard", license: null, source: null },
  ]);
});

test("묶음 파일: URL은 preview.html, zip은 site/, 원본 만료면 둘 다 없음", () => {
  const names = (k: string, e: boolean) => bundleFiles(k, e).map((f) => f.name);
  assert.ok(names("url", false).includes("preview.html"));
  assert.ok(names("zip", false).includes("site/"));
  assert.ok(!names("url", true).includes("preview.html") && !names("zip", true).includes("site/"));
});
