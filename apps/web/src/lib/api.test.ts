// npm test (node --test). 목업 서버로 클라이언트 오류 처리와 작업 폴링을 확인한다.
import assert from "node:assert/strict";
import { test } from "node:test";

process.env.NEXT_PUBLIC_MOCK = "1";
const { api, ApiError, pollJob } = await import("./api.ts");

test("서버 오류는 code·message·hint를 가진 ApiError", async () => {
  await assert.rejects(api.createProject("not a url"), (e) => e instanceof ApiError && e.code === "INVALID_URL" && e.status === 400);
});

test("수집 → 진단 작업을 끝까지 폴링하고 진행률을 알린다", async () => {
  const { project, job } = await api.createProject("https://example.com");
  const steps: string[] = [];
  const done = await pollJob(job.url, { intervalMs: 200, onUpdate: (j) => steps.push(j.status) });
  assert.equal(done.status, "finished");
  assert.ok(steps.includes("started"));
  const diag = await pollJob((await api.startDiagnosis(project.id)).url, { intervalMs: 200 });
  assert.equal(diag.status, "finished");
  assert.ok((await api.getDiagnosis(project.id)).signals.length > 0);
});

test("실패한 작업은 job.error를 ApiError로 던진다 (zip 업로드 안내 hint 포함)", async () => {
  const { job } = await api.createProject("https://fail.example.com");
  await assert.rejects(pollJob(job.url, { intervalMs: 200 }), (e) => e instanceof ApiError && e.code === "TIMEOUT" && !!e.hint);
});

test("abort하면 폴링을 멈춘다", async () => {
  const { job } = await api.createProject("https://example.com");
  const ctrl = new AbortController();
  setTimeout(() => ctrl.abort(), 300);
  await assert.rejects(pollJob(job.url, { intervalMs: 200, signal: ctrl.signal }), { name: "AbortError" });
});

test("zip 업로드: 성공하면 수집 작업, 서버가 거부하면 ApiError", async () => {
  const zip = (name: string) => new File([new Uint8Array([80, 75, 3, 4])], name, { type: "application/zip" });
  const { project, job } = await api.uploadProject(zip("site.zip"));
  assert.equal(project.source_type, "zip");
  assert.match(job.url, /^\/api\/jobs\//);
  await assert.rejects(api.uploadProject(zip("nohtml.zip")), (e) => e instanceof ApiError && e.code === "NO_HTML");
});
