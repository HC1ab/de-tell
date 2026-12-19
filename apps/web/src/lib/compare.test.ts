import assert from "node:assert/strict";
import { test } from "node:test";
import { causeLabel, colorValue, deltaStatus, groupChanges, type Change } from "./compare.ts";

const ch = (cause_type: string, cause_id: string, property = "color"): Change => ({ cause_type, cause_id, selector: "a", property, before: "x", after: "y" });

test("변경 내역은 원인별로 묶고 신호 원인이 먼저", () => {
  const g = groupChanges([ch("user_choice", "preset"), ch("signal", "S05"), ch("signal", "S01"), ch("signal", "S01", "background-color")]);
  assert.deepEqual(g.map((x) => [x.key, x.items.length]), [["signal:S01", 2], ["signal:S05", 1], ["user_choice:preset", 1]]);
});

test("원인 이름: 신호는 ID와 이름, 사용자 선택은 한글, 모르는 건 ID 그대로", () => {
  assert.equal(causeLabel(ch("signal", "S01"), { S01: "보라·인디고 주색" }), "S01 보라·인디고 주색");
  assert.equal(causeLabel(ch("signal", "S99"), {}), "S99");
  assert.equal(causeLabel(ch("user_choice", "mood"), {}), "색감");
  assert.equal(causeLabel(ch("user_choice", "x.y"), {}), "x.y");
});

test("신호 전후 상태", () => {
  assert.equal(deltaStatus({ strength_before: 1, strength_after: 0 }), "gone");
  assert.equal(deltaStatus({ strength_before: 1, strength_after: 0.5 }), "less");
  assert.equal(deltaStatus({ strength_before: 0.5, strength_after: 0.5 }), "same");
  assert.equal(deltaStatus({ strength_before: 0, strength_after: 0.3 }), "more");
});

test("색 값만 견본으로", () => {
  assert.equal(colorValue("#c8553d"), "#c8553d");
  assert.equal(colorValue(" rgb(99, 102, 241) "), "rgb(99, 102, 241)");
  assert.equal(colorValue("16px"), null);
  assert.equal(colorValue("linear-gradient(#000, #fff)"), null);
});
