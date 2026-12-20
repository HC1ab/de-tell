// API 없이 화면을 만들 때 쓰는 가짜 서버 (NEXT_PUBLIC_MOCK=1). 응답 모양은 생성 타입으로 묶어 API가 바뀌면 타입 오류가 난다.
// 작업 id에 시작 시각을 넣어 상태를 저장하지 않는다 (새로고침해도 이어짐).
// URL에 'fail'이 들어가면 수집이 실패한다 (FR-01 'HTML 업로드' 안내 확인용). zip 이름에 'nohtml'이 들어가면 업로드가 거부된다.
import type { Diagnosis, Job, JobRef, Project, ProjectCreated, Restyle, Signal } from "./api.ts";
import type { PresetsOut, RestyleStarted } from "./direction.ts";
import type { StyleDnaOut, StyleDnaPatch } from "./reference.ts";

export const MOCK_JOB_MS = 2000;
const PROJECT_ID = "00000000-0000-4000-8000-000000000001";

const STEPS: Record<string, [string, number][]> = {
  collect: [["페이지 수집 중", 10], ["저장 중", 85]],
  fail: [["페이지 수집 중", 10]],
  diagnose: [["스타일 트리 읽는 중", 10], ["신호 판정 중", 40], ["저장 중", 90]],
  reference: [["참고 페이지 수집 중", 10], ["스타일 추출 중", 70]],
  restyle: [["원본 불러오는 중", 2], ["3안 토큰 계획 중", 20], ["패치 적용·미리보기 찍는 중", 55], ["보존 검증 중", 80], ["저장 중", 97]],
};
const SELECTION_ID = "00000000-0000-4000-8000-000000000030";
const DNA_ID = "00000000-0000-4000-8000-000000000020";
const RESULTS: Record<string, Record<string, unknown>> = {
  collect: { project_id: PROJECT_ID },
  diagnose: { project_id: PROJECT_ID },
  reference: { style_dna_id: DNA_ID },
  restyle: { selection_id: SELECTION_ID },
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
    verdict: {
      looks_ai: true,
      nearest: "lovable",
      distances: { gamma: 0.61, replit: 0.48, lovable: 0.31, designer: 0.72 },
      evidence: hits.slice(0, 3).map((s) => s.id),
      evidence_names: hits.slice(0, 3).map((s) => s.name),
    },
  };
}

// config/presets.yaml과 같은 값 (추천 순위·이유만 목업)
const PRESETS: PresetsOut = {
  recommended: "tech_minimal",
  presets: (
    [
      ["tech_minimal", "테크 미니멀", "원본 브랜드색을 살린 절제된 산세리프", { relative: 25 }, ["sans"], [0, 1], ["제목·본문에 'AI·자동화·플랫폼'", "원본 팔레트가 차가운 쪽"]],
      ["editorial", "에디토리얼", "잡지처럼 글꼴 대비가 크고 장식이 적은 지면", { relative: 40 }, ["serif"], [0], ["원본 팔레트가 차가운 쪽"]],
      ["brutalism", "브루탈리즘", "모서리 없는 굵은 경계와 날것의 대비", { any: true }, ["sans", "display"], [0], []],
      ["retro_poster", "레트로 포스터", "강한 원색과 굵은 제목 글꼴, 평평한 면", { ranges: [[15, 75], [180, 230]] }, ["display", "serif"], [0, 1], []],
      ["local_shop", "따뜻한 동네 가게", "따뜻한 색과 둥근 모서리의 친근한 가게", { ranges: [[20, 100]] }, ["sans", "serif", "handwriting"], [1, 2], []],
      ["handmade", "손맛 핸드메이드", "흙색·초록 계열과 손글씨 느낌의 공방", { ranges: [[20, 160]] }, ["handwriting", "serif"], [1, 2], []],
    ] as const
  ).map(([id, name, description, accent_hue, font_class, radius, reasons], i) => ({
    id, name, description, ranges: { accent_hue, font_class, radius }, rank: i + 1, reasons: [...reasons],
  })),
};

const LABELS = ["conservative", "balanced", "bold"] as const;
const delta = (id: string, before: number, after: number) => {
  const s = SIGNALS.find((x) => x.id === id)!;
  return { id, name: s.name, grade: s.grade, group: s.group, weight: s.weight, strength_before: s.strength, strength_after: after,
    score_before: before, score_after: Math.round(s.weight * after * 10) / 10 };
};
const guard = (kind: string, passed = true, reasons: string[] = []) => ({ kind, passed, attempts: passed ? 1 : 3, reasons });
const change = (cause_id: string, selector: string, property: string, before: string, after: string) =>
  ({ cause_type: /^S\d+$/.test(cause_id) ? "signal" : "user_choice", cause_id, selector, property, before, after });

// 3안: 보수적은 글꼴을 그대로 둬서 S05가 남고, 과감은 배경까지 바꾼다 (public/mock/after-*.svg 그림과 맞춤)
function restyle(variant: 1 | 2 | 3): Restyle {
  const primary = ["#3d5a80", "#c8553d", "#e9b949"][variant - 1];
  const font = variant === 1 ? null : variant === 2 ? "Gowun Batang, serif" : "Black Han Sans, sans-serif";
  const before = Object.fromEntries(SIGNALS.map((x) => [x.id, x.score]));
  const signals = [
    delta("S01", before.S01, 0),
    delta("S02", before.S02, variant === 1 ? 0.5 : 0),
    delta("S05", before.S05, font ? 0 : 1),
    delta("S10", before.S10, variant === 3 ? 0.25 : 0.5),
  ];
  const changes = [
    change("S01", "html > body > header > a", "background-color", "rgb(99, 102, 241)", primary),
    change("S01", "html > body > section:nth-of-type(1) > a", "background-color", "rgb(99, 102, 241)", primary),
    change("S02", "html > body > section:nth-of-type(1) > h1", "background-image", "linear-gradient(135deg, #6366f1, #a855f7)", "none"),
    ...(font ? [change("S05", "html > body", "font-family", "Inter, sans-serif", font)] : []),
    change("S10", "html > body > section:nth-of-type(2) > div:nth-of-type(1)", "border-radius", "16px", variant === 3 ? "0px" : "4px"),
    ...(variant > 1 ? [change("preset", "html > body", "background-color", "rgb(11, 11, 18)", variant === 2 ? "#f4efe6" : "#1f2a24")] : []),
  ];
  const id = `00000000-0000-4000-8000-00000000004${variant}`;
  return {
    id,
    selection_id: SELECTION_ID,
    variant,
    label: LABELS[variant - 1],
    visible: true,
    score_after: Math.round(signals.reduce((a, x) => a + x.score_after, 0) * 10) / 10,
    signals,
    remaining_signals: font ? [] : ["S05"],
    reference: variant === 2 ? { strength: 60, stack: 2, retention: 0.72, reflection: 0.41, different_axes: 3 } : null,
    token_plan: { label: LABELS[variant - 1], probability: [0.5, 0.3, 0.2][variant - 1], tokens: { "color.primary": primary }, causes: { "color.primary": [{ type: "signal", id: "S01" }] } },
    style_vector: null,
    guards: [
      guard("preservation"),
      font ? guard("regate") : guard("regate", false, ["S05 기본 글꼴만 사용: 보수적 안은 글꼴을 바꾸지 않아 3회 보정 뒤에도 남았습니다."]),
      guard("diversity"),
      guard("cliche"),
      ...(variant === 2 ? [guard("reference")] : []),
    ],
    changes,
    suggestions: [
      { signal: "S17", kind: "copy", selector: "html > body > section:nth-of-type(1) > p", text: "더 빠르게, 더 스마트하게. 몇 분 만에 모든 것을 자동화하세요.", match: "더 빠르게, 더 스마트하게", message: "어디서나 쓰는 상투 문구입니다. 이 서비스만의 구체적인 장점으로 바꿔 보세요.", alternatives: variant === 1 ? [] : ["주문 처리 시간을 하루에서 10분으로 줄입니다.", "반복 입력 없이 한 번에 정리합니다."] },
      ...(variant === 3 ? [{ signal: "S15", kind: "emoji" as const, selector: "html > body > section:nth-of-type(1) > span", text: "✨ 새로운 AI 기능 출시", match: "✨", message: "문구 앞 이모지는 AI 도구의 기본값처럼 보입니다. 빼는 것을 권합니다.", alternatives: [] }] : []),
    ],
    files: { patch: "", desktop: `/mock/after-${variant}-desktop.svg`, mobile: `/mock/after-${variant}-mobile.svg` },
    prompt_version: "mock",
    model_version: "mock",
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
  if (method === "GET" && p.startsWith("/presets")) return reply(PRESETS);
  if (method === "POST" && /^\/projects\/[^/]+\/restyles$/.test(p)) {
    const started: RestyleStarted = { selection_id: SELECTION_ID, job: jobRef("restyle") };
    return reply(started, 202);
  }
  if (method === "GET" && (m = /^\/selections\/([^/]+)\/restyles$/.exec(p))) {
    if (m[1] !== SELECTION_ID) return error(404, "NOT_FOUND", "선택을 찾을 수 없습니다.");
    return reply({ selection_id: SELECTION_ID, restyles: [restyle(1), restyle(2), restyle(3)] });
  }
  if (method === "GET" && (m = /^\/restyles\/[^/]+4([123])$/.exec(p))) return reply(restyle(Number(m[1]) as 1 | 2 | 3));
  if ((m = /^\/projects\/([^/]+)(\/\w+)?$/.exec(p))) {
    if (method === "GET" && !m[2]) return reply(project(true));
    if (method === "POST" && m[2] === "/diagnose") return reply(jobRef("diagnose"), 202);
    if (method === "GET" && m[2] === "/diagnosis") return reply(diagnosis());
  }
  return error(404, "NOT_FOUND", `목업에 없는 요청입니다: ${method} ${path}`);
}

const stripNull = <T extends object>(o: T) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== null && v !== undefined));
