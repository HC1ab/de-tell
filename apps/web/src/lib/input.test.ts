import assert from "node:assert/strict";
import { test } from "node:test";
import { MAX_ZIP_BYTES, checkZip, normalizeUrl } from "./input.ts";

test("스킴이 없으면 https://를 붙인다", () => {
  assert.deepEqual(normalizeUrl("  example.com/pricing "), { url: "https://example.com/pricing" });
  assert.deepEqual(normalizeUrl("http://example.com"), { url: "http://example.com/" });
});

test("쓸 수 없는 주소는 오류", () => {
  for (const bad of ["", "   ", "ftp://example.com", "javascript:alert(1)", "hello", "https://"]) {
    assert.ok("error" in normalizeUrl(bad), bad);
  }
});

test("zip은 확장자·크기를 본다", () => {
  assert.equal(checkZip({ name: "site.ZIP", size: 1000 }), null);
  assert.match(checkZip({ name: "index.html", size: 1000 }) ?? "", /zip 파일만/);
  assert.match(checkZip({ name: "site.zip", size: MAX_ZIP_BYTES + 1 }) ?? "", /20MB/);
  assert.match(checkZip({ name: "site.zip", size: 0 }) ?? "", /빈 파일/);
});
