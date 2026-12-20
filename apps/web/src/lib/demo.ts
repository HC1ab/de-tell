// 시연용 데모 모드 (이스터에그). 어떤 주소를 넣어도 미리 뽑아 둔 운세클릭(https://unseclick.com/) 진단과 3안을 보여 준다.
// 화면 흐름(수집 → 진단 → 방향 고르기 → 3안 생성 → 비교 → 내보내기)은 실제와 같고, 서버 대신 public/demo/의 기록을 돌려준다.
// 원본 진단·스타일 트리는 2026-12-20 실제 서버 결과, 3안은 Opus 5.5로 새로 만든 HTML을 렌더·재진단한 결과다.
// 켜고 끄기는 탭 단위(sessionStorage). 참고 디자인 추출 등 기록이 없는 요청은 목업(mock.ts)이 받는다.
import type { Diagnosis, Job, JobRef, Project, ProjectCreated, RestyleList } from "./api.ts";
import type { PresetsOut, RestyleStarted } from "./direction.ts";

export const DEMO_KEY = "detell-demo";
export const DEMO_URL = "https://unseclick.com/";
export const isDemo = () => typeof window !== "undefined" && sessionStorage.getItem(DEMO_KEY) === "1";
const listeners = new Set<() => void>();
/** useSyncExternalStore(subscribeDemo, isDemo, () => false)로 켜짐 여부를 읽는다 */
export const subscribeDemo = (f: () => void) => (listeners.add(f), () => void listeners.delete(f));
export function setDemo(on: boolean) {
  if (on) sessionStorage.setItem(DEMO_KEY, "1");
  else sessionStorage.removeItem(DEMO_KEY);
  listeners.forEach((f) => f());
}

const PROJECT_ID = "29ceea62-2507-4f3f-9f45-55c033229e65";
const SELECTION_ID = "29ceea62-0000-4000-8000-000000000030";

// 실제 작업 단계 이름에 맞춘 진행 표시. 길이는 설명할 시간을 남긴 값
const STEPS: Record<string, { ms: number; steps: [string, number][] }> = {
  collect: { ms: 3000, steps: [["페이지 수집 중", 10], ["스크린샷·스타일 트리 저장 중", 70]] },
  diagnose: { ms: 4000, steps: [["스타일 트리 읽는 중", 10], ["신호 판정 중", 40], ["저장 중", 90]] },
  restyle: {
    ms: 15000,
    steps: [
      ["원본 문구 추출 중", 5],
      ["기준점 레퍼런스 화면 읽는 중", 15],
      ["새 레이아웃 설계 중", 30],
      ["HTML 생성 중", 50],
      ["렌더·재진단 중", 75],
      ["진단 결과로 다듬는 중", 90],
    ],
  },
};
const RESULTS: Record<string, Record<string, unknown>> = {
  collect: { project_id: PROJECT_ID },
  diagnose: { project_id: PROJECT_ID },
  restyle: { selection_id: SELECTION_ID },
};

const reply = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
const file = async <T>(name: string): Promise<T> => (await fetch(`/demo/${name}`)).json();

const jobRef = (kind: string): JobRef => {
  const id = `demo-${kind}-${Date.now()}`;
  return { id, status: "queued", url: `/api/jobs/${id}` };
};

function job(id: string): Job | null {
  const m = /^demo-(\w+)-(\d+)$/.exec(id);
  const spec = m && STEPS[m[1]];
  if (!m || !spec) return null;
  const started = Number(m[2]);
  const elapsed = Date.now() - started;
  const base = { id, queue: m[1], enqueued_at: new Date(started).toISOString() };
  if (elapsed < spec.ms) {
    const [step, percent] = spec.steps[Math.floor((elapsed / spec.ms) * spec.steps.length)];
    return { ...base, status: "started", progress: { step, percent } };
  }
  const ended_at = new Date(started + spec.ms).toISOString();
  return { ...base, status: "finished", progress: { step: "완료", percent: 100 }, result: RESULTS[m[1]], ended_at };
}

// 스냅샷 파일은 서버 주소 대신 public/demo/, 만료는 하루 뒤로
async function project(withSnapshots: boolean): Promise<Project> {
  const p = await file<Project>("project.json");
  const expires = new Date(Date.now() + 24 * 3600_000).toISOString();
  const snapshots = (p.snapshots ?? []).map((s) => ({
    ...s,
    expires_at: expires,
    files: { screenshot: `/demo/before-${s.viewport}.png`, dom: "", styles: `/demo/${s.viewport}-styles.json` },
  }));
  return { ...p, snapshots: withSnapshots ? snapshots : [], originals_expired: false };
}

export async function demoFetch(path: string, init?: RequestInit): Promise<Response> {
  init?.signal?.throwIfAborted();
  if (!path.startsWith("/api/")) return fetch(path, init);
  const method = init?.method ?? "GET";
  const p = path.replace(/^\/api/, "");
  let m: RegExpExecArray | null;

  if (method === "POST" && (p === "/projects" || p === "/projects/upload")) {
    const created: ProjectCreated = { project: await project(false), job: jobRef("collect") };
    return reply(created, 202);
  }
  if (method === "GET" && (m = /^\/jobs\/(demo-[^/]+)$/.exec(p))) return reply(job(m[1]));
  if (method === "GET" && p.startsWith("/presets")) return reply(await file<PresetsOut>("presets.json"));
  if (method === "POST" && /^\/projects\/[^/]+\/restyles$/.test(p)) {
    const started: RestyleStarted = { selection_id: SELECTION_ID, job: jobRef("restyle") };
    return reply(started, 202);
  }
  if (method === "GET" && /^\/selections\/[^/]+\/restyles$/.test(p)) return reply(await file<RestyleList>("restyles.json"));
  if (method === "GET" && (m = /^\/restyles\/([^/]+)$/.exec(p))) {
    const r = (await file<RestyleList>("restyles.json")).restyles.find((x) => x.id === m![1]);
    if (r) return reply(r);
  }
  if ((m = /^\/projects\/[^/]+(\/\w+)?$/.exec(p))) {
    if (method === "GET" && !m[1]) return reply(await project(true));
    if (method === "POST" && m[1] === "/diagnose") return reply(jobRef("diagnose"), 202);
    if (method === "GET" && m[1] === "/diagnosis") return reply(await file<Diagnosis>("diagnosis.json"));
  }
  return (await import("./mock.ts")).mockFetch(path, init);
}

/** 데모 3안의 내보내기 묶음 (index.html 한 장) */
export const demoExportUrl = (restyleId: string) => `/demo/export-${restyleId.slice(-1)}.zip`;
