// API 없이 화면을 만들 때 쓰는 가짜 서버 (NEXT_PUBLIC_MOCK=1). 응답 모양은 생성 타입으로 묶어 API가 바뀌면 타입 오류가 난다.
// 작업 id에 시작 시각을 넣어 상태를 저장하지 않는다 (새로고침해도 이어짐).
// URL에 'fail'이 들어가면 수집이 실패한다 (FR-01 'HTML 업로드' 안내 확인용). zip 이름에 'nohtml'이 들어가면 업로드가 거부된다.
import type { Diagnosis, Job, JobRef, Project, ProjectCreated, Signal } from "./api.ts";
import type { StyleDnaOut, StyleDnaPatch } from "./reference.ts";

export const MOCK_JOB_MS = 2000;
const PROJECT_ID = "00000000-0000-4000-8000-000000000001";

const STEPS: Record<string, [string, number][]> = {
  collect: [["페이지 수집 중", 10], ["저장 중", 85]],
  fail: [["페이지 수집 중", 10]],
  diagnose: [["스타일 트리 읽는 중", 10], ["신호 판정 중", 40], ["저장 중", 90]],
  reference: [["참고 페이지 수집 중", 10], ["스타일 추출 중", 70]],
};
const DNA_ID = "00000000-0000-4000-8000-000000000020";
const RESULTS: Record<string, Record<string, unknown>> = {
  collect: { project_id: PROJECT_ID },
  diagnose: { project_id: PROJECT_ID },
  reference: { style_dna_id: DNA_ID },
};

const reply = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
const error = (status: number, code: string, message: string, hint: string | null = null) =>
  reply({ error: { code, message, hint } }, status);

const jobRef = (kind: keyof typeof STEPS): JobRef => {
  const id = `mock-${kind}-${Date.now()}`;
  return { id, status: "queued", url: `/api/jobs/${id}` };
};

function project(withSnapshots: boolean): Project {
  const now = new Date();
  const expires = new Date(now.getTime() + 24 * 3600_000).toISOString();
  const snap = (viewport: string) => ({
    id: `00000000-0000-4000-8000-00000000000${viewport === "desktop" ? 2 : 3}`,
    viewport,
    final_url: "https://example.com/",
    http_status: 200,
    created_at: now.toISOString(),
    expires_at: expires,
    files: { screenshot: `/mock/${viewport}.svg`, dom: "", styles: `/mock/${viewport}-styles.json` },
  });
  return {
    id: PROJECT_ID,
    source_type: "url",
    source_url: "https://example.com/",
    created_at: now.toISOString(),
    snapshots: withSnapshots ? [snap("desktop"), snap("mobile")] : [],
    originals_expired: false,
  };
}

function job(id: string): Job | null {
  const m = /^mock-(\w+)-(\d+)$/.exec(id);
  const steps = m && STEPS[m[1]];
  if (!m || !steps) return null;
  const started = Number(m[2]);
  const elapsed = Date.now() - started;
  const base = { id, queue: m[1], enqueued_at: new Date(started).toISOString() };
  if (elapsed < MOCK_JOB_MS) {
    const [step, percent] = steps[Math.floor((elapsed / MOCK_JOB_MS) * steps.length)];
    return { ...base, status: "started", progress: { step, percent } };
  }
  const ended_at = new Date(started + MOCK_JOB_MS).toISOString();
  if (m[1] === "fail") {
    const error = { code: "TIMEOUT", message: "제한 시간 안에 페이지를 수집하지 못했습니다.", hint: "URL로 수집하지 못했습니다. HTML·CSS 파일(zip)을 올려 주세요." };
    return { ...base, status: "failed", error, ended_at };
  }
  return { ...base, status: "finished", progress: { step: "완료", percent: 100 }, result: RESULTS[m[1]], ended_at };
}

const signal = (s: Pick<Signal, "id" | "name" | "area" | "grade" | "weight" | "group" | "strength" | "selectors" | "note" | "fix" | "source">): Signal => ({
  ...s,
  score: Math.round(s.weight * s.strength * 10) / 10,
  implemented: true,
  target_count: s.selectors?.length ?? 0,
});

// 선택자는 public/mock/*-styles.json과 같다 (상자 위치는 *.svg 그림과 맞춤)
const HERO = "html > body > section:nth-of-type(1)";
const SIGNALS: Signal[] = [
  signal({ id: "S01", name: "보라·인디고 주색", area: "color", grade: "P0", weight: 10, group: "removable", strength: 0.75,
    selectors: ["html > body > header > a", `${HERO} > a`, "html > body > section:nth-of-type(3) > a"], note: "버튼·링크 4개 중 3개가 보라·인디고",
    source: "Anthropic 블로그, Krebs, Tailwind indigo-500",
    fix: "선택 색감·브랜드색으로 역할 팔레트를 만들어 교체 (잠근 색이면 면적·조합색으로 완화)" }),
  signal({ id: "S02", name: "그라데이션 남용 (배경·버튼·제목 글자)", area: "color", grade: "P0", weight: 10, group: "removable", strength: 1,
    selectors: [`${HERO} > h1`, HERO], note: "버튼·섹션·장식 2개 중 배경 그라데이션 1개, 글자 그라데이션 1개",
    source: "Krebs, avoid-ai-design, Anthropic SKILL.md",
    fix: "글자 그라데이션은 단색으로, 배경 그라데이션은 제거하거나 같은 색상 안의 명도 차만 남김" }),
  signal({ id: "S05", name: "기본 글꼴만 사용", area: "type", grade: "P0", weight: 10, group: "removable", strength: 1,
    selectors: ["html > body"], note: "제목·본문 모두 Inter", source: "Anthropic 블로그, Krebs, 120개 분석 60%",
    fix: "제목·본문 글꼴을 1~2종으로 뚜렷이 다르게 바꾸고 타입 스케일 설정" }),
  signal({ id: "S10", name: "아이콘 얹은 같은 카드 3~4열", area: "layout", grade: "P0", weight: 8, group: "mitigate", strength: 0.5,
    selectors: [1, 2, 3].map((i) => `html > body > section:nth-of-type(2) > div:nth-of-type(${i})`), note: "같은 모양 카드 3열 한 줄",
    source: "Krebs, 120개 분석 63%, Boussioux", fix: "배치는 두고 카드마다 모서리·그림자·배경 위계를 달리해 완화" }),
  signal({ id: "S03", name: "색 있는 글로우·글래스 카드", area: "color", grade: "P1", weight: 6, group: "removable", strength: 0,
    selectors: [], note: "", source: "Krebs, Impeccable", fix: "글로우·글래스를 제거하고 깊이가 필요한 곳 하나만 중립색 그림자로 남김" }),
  { ...signal({ id: "S06", name: "템플릿화된 제목 글꼴", area: "type", grade: "P1", weight: 4, group: "removable", strength: 0,
    selectors: [], note: "", source: "Krebs, Anthropic 블로그", fix: "템플릿 제목 글꼴을 다른 후보로 교체" }), implemented: false },
];

function diagnosis(): Diagnosis {
  const hits = SIGNALS.filter((s) => s.strength > 0);
  const total = hits.reduce((a, s) => a + s.score, 0);
  return {
    id: "00000000-0000-4000-8000-000000000010",
    project_id: PROJECT_ID,
    snapshot_id: "00000000-0000-4000-8000-000000000002",
    created_at: new Date().toISOString(),
    total_score: total,
    removable_score: hits.filter((s) => s.group === "removable").reduce((a, s) => a + s.score, 0),
    pattern_count: hits.length,
    pattern_level: hits.length >= 4 ? "high" : hits.length >= 2 ? "medium" : "low",
    signals: SIGNALS,
  };
}

// 고친 내용은 새로고침 전까지 유지
let dna: StyleDnaOut = {
  id: DNA_ID,
  project_id: PROJECT_ID,
  source_type: "url",
  source_url: "https://reference.example.com/",
  confirmed_by_user: false,
  dna: {
    source: "url",
    palette: [
      { hex: "#f4efe6", role: "background", area: 0.52 },
      { hex: "#1f2a24", role: "text", area: 0.18 },
      { hex: "#2f5d50", role: "primary", area: 0.12 },
      { hex: "#c8553d", role: "accent", area: 0.06 },
      { hex: "#e6dccb", role: "surface", area: 0.12 },
    ],
    font_class: "serif",
    font_candidates: ["Gowun Batang", "Nanum Myeongjo"],
    radius: 0,
    shadow: 0,
    density: "loose",
    confirmed_by_user: false,
  },
};

export async function mockFetch(path: string, init?: RequestInit): Promise<Response> {
  init?.signal?.throwIfAborted();
  if (!path.startsWith("/api/")) return fetch(path, init); // public/mock/의 스크린샷·스타일 트리
  const method = init?.method ?? "GET";
  const p = path.replace(/^\/api/, "");
  let m: RegExpExecArray | null;

  if (method === "POST" && p === "/projects") {
    const { url } = JSON.parse(String(init?.body ?? "{}"));
    if (!/^https?:\/\/\S+\.\S+/.test(url ?? "")) return error(400, "INVALID_URL", "http 또는 https 주소를 입력해 주세요.");
    const created: ProjectCreated = { project: project(false), job: jobRef(url.includes("fail") ? "fail" : "collect") };
    return reply(created, 202);
  }
  if (method === "POST" && p === "/projects/upload") {
    const file = init?.body instanceof FormData ? init.body.get("file") : null;
    if (!(file instanceof File) || file.name.includes("nohtml"))
      return error(400, "NO_HTML", "zip 안에 HTML 파일이 없습니다. index.html을 넣어 주세요.");
    const created: ProjectCreated = { project: { ...project(false), source_type: "zip", source_url: null }, job: jobRef("collect"), entry: "index.html" };
    return reply(created, 202);
  }
  if (method === "GET" && (m = /^\/jobs\/([^/]+)$/.exec(p))) {
    const j = job(m[1]);
    return j ? reply(j) : error(404, "NOT_FOUND", "작업을 찾을 수 없습니다.");
  }
  if (method === "POST" && /^\/projects\/[^/]+\/reference$/.test(p)) {
    const { url } = JSON.parse(String(init?.body ?? "{}"));
    if (!/^https?:\/\/\S+\.\S+/.test(url ?? "")) return error(400, "INVALID_URL", "http 또는 https 주소를 입력해 주세요.");
    return reply(jobRef(url.includes("fail") ? "fail" : "reference"), 202);
  }
  if (method === "POST" && /^\/projects\/[^/]+\/reference\/screenshots$/.test(p)) {
    const n = init?.body instanceof FormData ? init.body.getAll("files").length : 0;
    if (n < 1 || n > 3) return error(400, "TOO_MANY_FILES", "참고 스크린샷은 1~3장까지 올릴 수 있습니다.");
    dna = { ...dna, source_type: "screenshot", source_url: null, dna: { ...dna.dna, source: "screenshot" } };
    return reply(jobRef("reference"), 202);
  }
  if ((m = /^\/style-dnas\/([^/]+)$/.exec(p))) {
    if (m[1] !== DNA_ID) return error(404, "NOT_FOUND", "스타일 DNA를 찾을 수 없습니다.");
    if (method === "GET") return reply(dna);
    if (method === "PATCH") {
      const { confirmed, ...changes }: StyleDnaPatch = JSON.parse(String(init?.body ?? "{}"));
      const confirmedBy = confirmed ?? dna.confirmed_by_user;
      dna = { ...dna, confirmed_by_user: confirmedBy, dna: { ...dna.dna, ...stripNull(changes), confirmed_by_user: confirmedBy } };
      return reply(dna);
    }
  }
  if ((m = /^\/projects\/([^/]+)(\/\w+)?$/.exec(p))) {
    if (method === "GET" && !m[2]) return reply(project(true));
    if (method === "POST" && m[2] === "/diagnose") return reply(jobRef("diagnose"), 202);
    if (method === "GET" && m[2] === "/diagnosis") return reply(diagnosis());
  }
  return error(404, "NOT_FOUND", `목업에 없는 요청입니다: ${method} ${path}`);
}

const stripNull = <T extends object>(o: T) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== null && v !== undefined));
