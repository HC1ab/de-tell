import assert from "node:assert/strict";
import { test } from "node:test";
import {
  brandCandidates,
  buildSelection,
  hexToOklch,
  isS01Color,
  nodeLabel,
  oklchToHex,
  parseCssColor,
  pickNode,
  presetHueConflicts,
  sectionNodes,
  type FullTree,
  type PresetOut,
} from "./direction.ts";

const box = (x: number, y: number, w: number, h: number) => ({ x, y, w, h });
const tree: FullTree = {
  page: { viewport: { name: "desktop", width: 1440, height: 900 }, doc_width: 1440, doc_height: 1000 },
  nodes: [
    { id: 0, parent: null, tag: "html", selector: "html", bbox: box(0, 0, 1440, 1000), visible: true, styles: { "background-color": "rgb(11, 11, 18)" } },
    { id: 1, parent: 0, tag: "body", selector: "html > body", bbox: box(0, 0, 1440, 1000), visible: true, styles: { "background-color": "rgb(255, 0, 0)" } },
    { id: 2, parent: 1, tag: "section", selector: "html > body > section", bbox: box(0, 0, 1440, 600), visible: true, styles: { "background-color": "rgb(240, 240, 240)" } },
    { id: 3, parent: 2, tag: "h1", selector: "html > body > section > h1", text: "동네 빵집 소금빵", bbox: box(100, 100, 800, 80), visible: true, styles: { color: "rgb(99, 102, 241)" } },
    { id: 4, parent: 2, tag: "a", selector: "html > body > section > a", text: "주문", bbox: box(100, 300, 200, 50), visible: true, styles: { "background-color": "oklch(0.7 0.15 45)" } },
    { id: 5, parent: 1, tag: "footer", selector: "html > body > footer", bbox: box(0, 900, 1440, 20), visible: true },
    { id: 6, parent: 2, tag: "div", selector: "html > body > section > div", bbox: box(0, 0, 10, 10), visible: false },
  ],
};

test("색 변환: Tailwind v3 indigo-500(#6366f1)은 OKLCH 약 (0.585, 0.204, 277), 왕복하면 같은 hex", () => {
  const c = hexToOklch("#6366f1");
  assert.ok(Math.abs(c.l - 0.585) < 0.01 && Math.abs(c.c - 0.204) < 0.01 && Math.abs(c.h - 277) < 1);
  for (const hex of ["#6366f1", "#ff6b5b", "#14213d", "#000000", "#ffffff"]) assert.equal(oklchToHex(hexToOklch(hex)), hex);
});

test("계산된 스타일 색 읽기: rgb·rgba·oklch, 반투명·투명은 버림", () => {
  assert.equal(parseCssColor("rgb(99, 102, 241)"), "#6366f1");
  assert.equal(parseCssColor("rgba(99, 102, 241, 0.9)"), "#6366f1");
  assert.equal(parseCssColor("rgba(0, 0, 0, 0)"), null);
  assert.equal(parseCssColor("oklch(0.585 0.233 277 / 0.2)"), null);
  assert.ok(isS01Color(parseCssColor("oklch(0.585 0.233 277)")!));
  assert.equal(parseCssColor("transparent"), null);
});

test("브랜드색 후보: 넓게 쓰인 유채색 순, 페이지 바탕·무채색은 뺌", () => {
  const c = brandCandidates(tree);
  // 제목 글자 800×80×0.2=12800 > 버튼 배경 200×50=10000. body의 빨강·섹션의 회색은 빠짐
  assert.deepEqual(c.map((x) => x.hex), ["#6366f1", parseCssColor("oklch(0.7 0.15 45)")]);
  assert.ok(Math.abs(c.reduce((a, x) => a + x.share, 0) - 1) < 1e-9);
});

test("S01 범위: 보라·인디고만", () => {
  assert.ok(isS01Color("#6366f1"));
  assert.ok(isS01Color("#a855f7"));
  assert.ok(!isS01Color("#ff6b5b"));
  assert.ok(!isS01Color("#14213d"));
});

test("클릭 위치의 가장 안쪽 보이는 요소, 섹션 목록과 이름", () => {
  assert.equal(pickNode(tree, 150, 320)?.tag, "a");
  assert.equal(pickNode(tree, 5, 5)?.tag, "section"); // 숨은 div는 건너뜀
  assert.equal(pickNode(tree, 5, 950), null); // body만 덮음
  assert.deepEqual(sectionNodes(tree).map((n) => n.tag), ["section"]); // footer는 40px 미만
  assert.equal(nodeLabel(tree, tree.nodes[2]), "섹션: 동네 빵집 소금빵");
});

test("프리셋 강조색 범위 밖의 고정 색만 충돌 (360 감싸기, 상대 범위는 충돌 없음)", () => {
  const preset = (accent_hue: unknown): PresetOut => ({ id: "x", name: "x", description: "", ranges: { accent_hue } });
  assert.deepEqual(presetHueConflicts(preset({ ranges: [[20, 100]] }), ["#6366f1", "#ff6b5b", "#888888"]), ["#6366f1"]);
  assert.deepEqual(presetHueConflicts(preset({ ranges: [[340, 30]] }), ["#ff6b5b"]), []);
  assert.deepEqual(presetHueConflicts(preset({ relative: 40 }), ["#6366f1"]), []);
});

test("선택값: 확정 안 한 참고 디자인·속성 없는 참고 디자인은 보내지 않음", () => {
  const base = { lockColors: ["#6366f1"], lockSelectors: ["html > body > header"], preset: null };
  const s = buildSelection({ ...base, color: { kind: "mood", mood: "warm" }, reference: { dnaId: null, attrs: ["color"], strength: 60 } });
  assert.deepEqual(s, {
    locks: { colors: ["#6366f1"], selectors: ["html > body > header"] },
    mood: "warm",
    main_color: null,
    preset: null,
    reference_dna_id: null,
    reference_attrs: [],
    reference_strength: null,
    strength: "medium",
  });
  const r = buildSelection({ ...base, color: { kind: "main", hex: "#2f5d50" }, reference: { dnaId: "d", attrs: ["font"], strength: 90 } });
  assert.equal(r.main_color, "#2f5d50");
  assert.equal(r.mood, null);
  assert.deepEqual([r.reference_dna_id, r.reference_attrs, r.reference_strength], ["d", ["font"], 90]);
});

test("수정 강도: 기본은 medium, 고르면 그대로 보낸다 (#54)", () => {
  const base = { lockColors: [], lockSelectors: [], color: null, preset: null, reference: { dnaId: null, attrs: [], strength: 60 as const } };
  assert.equal(buildSelection(base).strength, "medium");
  assert.equal(buildSelection({ ...base, strength: "strong" }).strength, "strong");
});
