import assert from "node:assert/strict";
import { test } from "node:test";
import type { Signal } from "./api.ts";
import { boxesFor, fmt, splitSignals, type StyleTree } from "./diagnosis.ts";

const tree: StyleTree = {
  page: { viewport: { name: "mobile", width: 390, height: 844 }, doc_width: 390, doc_height: 1600 },
  nodes: [
    { selector: "html > body > h1", bbox: { x: 10, y: 20, w: 300, h: 40 }, visible: true },
    { selector: "html > body > nav", bbox: { x: 0, y: 0, w: 390, h: 60 }, visible: false },
    { selector: "html > body > hr", bbox: { x: 0, y: 90, w: 390, h: 0 }, visible: true },
  ],
};

test("보이는 요소만 상자로, 없거나 숨겨졌거나 크기 0이면 hidden", () => {
  const r = boxesFor(tree, ["html > body > h1", "html > body > nav", "html > body > hr", "html > body > footer"]);
  assert.deepEqual(r.boxes, [{ selector: "html > body > h1", box: { x: 10, y: 20, w: 300, h: 40 } }]);
  assert.equal(r.hidden, 3);
});

test("검출 신호는 점수 높은 순, 강도 0은 나머지", () => {
  const s = (id: string, score: number, strength: number) => ({ id, score, strength }) as Signal;
  const { hits, rest } = splitSignals([s("S05", 10, 1), s("S01", 7.5, 0.75), s("S02", 10, 1), s("S03", 0, 0)]);
  assert.deepEqual(hits.map((x) => x.id), ["S02", "S05", "S01"]);
  assert.deepEqual(rest.map((x) => x.id), ["S03"]);
});

test("점수 표기", () => {
  assert.equal(fmt(10), "10");
  assert.equal(fmt(7.5), "7.5");
  assert.equal(fmt(2.6666), "2.7");
});
