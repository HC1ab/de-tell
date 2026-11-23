import assert from "node:assert/strict";
import { test } from "node:test";
import { allowedStrengths, checkShots, clampStrength } from "./reference.ts";

test("강도 규칙: 글꼴은 60% 이상, 세 속성 모두면 60% 이하 (10.2절)", () => {
  assert.deepEqual(allowedStrengths([]), [30, 60, 90]);
  assert.deepEqual(allowedStrengths(["color"]), [30, 60, 90]);
  assert.deepEqual(allowedStrengths(["color", "font"]), [60, 90]);
  assert.deepEqual(allowedStrengths(["color", "font", "shape"]), [60]);
  assert.deepEqual(allowedStrengths(["color", "shape"]), [30, 60, 90]);
});

test("못 쓰게 된 강도는 가장 가까운 허용값으로", () => {
  assert.equal(clampStrength(["font"], 30), 60);
  assert.equal(clampStrength(["color", "font", "shape"], 90), 60);
  assert.equal(clampStrength(["color"], 90), 90);
});

test("스크린샷: PNG·JPG 1~3장, 10MB", () => {
  const f = (name: string, size = 1000, type = "image/png") => ({ name, size, type });
  assert.equal(checkShots([f("a.png"), f("b.jpg", 1000, "image/jpeg")]), null);
  assert.match(checkShots([]) ?? "", /골라/);
  assert.match(checkShots([f("1.png"), f("2.png"), f("3.png"), f("4.png")]) ?? "", /3장/);
  assert.match(checkShots([f("a.gif", 1000, "image/gif")]) ?? "", /PNG나 JPG/);
  assert.match(checkShots([f("a.png", 11 * 1024 * 1024)]) ?? "", /10MB/);
});
