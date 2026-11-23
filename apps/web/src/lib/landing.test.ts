import assert from "node:assert/strict";
import { test } from "node:test";
import { AFTER_SCORE, curve, ribbon, scanState, seg, SIGNALS, snap, TIMELINE } from "./landing.ts";

test("seg는 구간 밖에서 0·1로 고정", () => {
  assert.equal(seg(0.1, 0.2, 0.4), 0);
  assert.ok(Math.abs(seg(0.3, 0.2, 0.4) - 0.5) < 1e-9);
  assert.equal(seg(0.9, 0.2, 0.4), 1);
});

test("스크롤에 따라 신호를 하나씩 찾고, 변신이 끝나면 점수가 내려간다", () => {
  assert.equal(scanState(0).found.size, 0);
  assert.equal(scanState(0).score, 0);
  const full = SIGNALS.reduce((s, x) => s + x.weight, 0);
  const scanned = scanState(TIMELINE.scan[1]);
  assert.equal(scanned.found.size, SIGNALS.length);
  assert.equal(scanned.score, full);
  assert.equal(scanned.k, 0);
  const done = scanState(1);
  assert.equal(done.k, 1);
  assert.equal(done.score, AFTER_SCORE);
});

test("리본은 선 n개, 화면 안의 좌표", () => {
  const lines = ribbon(0.3, 1000, 800, 10, 8);
  assert.equal(lines.length, 10);
  const nums = lines.join(" ").match(/-?\d+(\.\d+)?/g)!.map(Number);
  assert.ok(nums.every((v) => v > -400 && v < 1400));
});

test("캐러셀: 가운데 카드는 정면, 멀수록 휘고 흐려진다", () => {
  const mid = curve(0);
  assert.equal(mid.x, 0);
  assert.equal(mid.opacity, 1);
  const side = curve(2);
  assert.ok(side.rotate < 0 && side.z < 0 && side.opacity < 1);
  assert.equal(curve(-1).x, -curve(1).x);
});

test("캐러셀은 카드마다 가운데에서 잠시 멈춘다", () => {
  assert.equal(snap(2), 2);
  assert.equal(snap(2.2), 2);
  assert.equal(snap(2.8), 3);
  assert.ok(snap(2.5) > 2 && snap(2.5) < 3);
});
