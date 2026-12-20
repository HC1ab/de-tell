import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { ANCHORS, ANCHOR_STYLES } from "./anchors.ts";

test("기준점 목록이 datasets/references.csv의 확인된 줄(status=ready)과 같다", () => {
  const csv = readFileSync(new URL("../../../../datasets/references.csv", import.meta.url), "utf8");
  // 따옴표 안에 쉼표가 있으므로 앞 4칸(ref_id,style,url,name)만 읽는다
  const rows = csv
    .trim()
    .split("\n")
    .slice(1)
    .filter((l) => l.endsWith(",ready"))
    .map((l) => l.split(",").slice(0, 4));
  assert.deepEqual(
    ANCHORS.map((a) => [a.id, a.style, a.url, a.name]),
    rows,
  );
  assert.ok(ANCHORS.every((a) => a.style in ANCHOR_STYLES));
});
