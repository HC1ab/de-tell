// npm test. 시연용 데모 서버: 작업 진행 → 완료와 기록 없는 요청의 목업 넘김
import assert from "node:assert/strict";
import { test } from "node:test";
import { demoExportUrl, demoFetch } from "./demo.ts";

const get = async (path: string) => (await demoFetch(path)).json();

test("3안 작업은 단계를 거쳐 끝나고 데모 선택 id를 돌려준다", async () => {
  const running = await get(`/api/jobs/demo-restyle-${Date.now()}`);
  assert.equal(running.status, "started");
  assert.equal(running.progress.step, "원본 문구 추출 중");
  const done = await get(`/api/jobs/demo-restyle-${Date.now() - 60_000}`);
  assert.equal(done.status, "finished");
  assert.match(done.result.selection_id, /^29ceea62-/);
});

test("기록 없는 요청(참고 디자인)은 목업이 받는다", async () => {
  const res = await demoFetch("/api/projects/x/reference", { method: "POST", body: JSON.stringify({ url: "https://ref.example.com" }) });
  assert.equal(res.status, 202);
});

test("내보내기 묶음은 안 번호로 고른다", () => {
  assert.equal(demoExportUrl("29ceea62-0000-4000-8000-000000000042"), "/demo/export-2.zip");
});
