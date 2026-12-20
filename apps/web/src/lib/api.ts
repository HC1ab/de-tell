// de-tell API 클라이언트. 요청·응답 타입은 openapi.json에서 생성한 api-types.ts를 쓴다 (npm run api:types).
// 주소는 상대 경로 /api/...: next.config.ts의 rewrites가 API 서버로 넘긴다. 서버가 주는 job.url·스냅샷 파일 주소도 그대로 쓸 수 있다.
// NEXT_PUBLIC_MOCK=1이면 서버 대신 mock.ts가, 시연용 데모 모드(demo.ts)가 켜져 있으면 demo.ts가 응답한다.
import type { components } from "./api-types";
import type { StyleTree } from "./diagnosis.ts";
import type { StyleDnaOut, StyleDnaPatch } from "./reference.ts";
import type { PresetsOut, RestyleStarted, Selection } from "./direction.ts";
import { demoExportUrl, isDemo } from "./demo.ts";

type S = components["schemas"];
export type Project = S["ProjectOut"];
export type ProjectCreated = S["ProjectCreated"];
export type JobRef = S["JobRef"];
export type Job = S["JobOut"];
export type Diagnosis = S["DiagnosisOut"];
export type Signal = S["SignalOut"];
export type Restyle = S["RestyleOut"];
export type RestyleList = S["RestyleList"];

export const MOCK = process.env.NEXT_PUBLIC_MOCK === "1";

/** API 오류 {code, message, hint}. 작업 실패(job.error)도 같은 모양으로 던진다. status 0은 서버에 닿지 못한 경우. */
export class ApiError extends Error {
  name = "ApiError";
  code: string;
  hint: string | null;
  status: number;
  constructor(code: string, message: string, hint: string | null = null, status = 0) {
    super(message);
    this.code = code;
    this.hint = hint;
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = MOCK
      ? await (await import("./mock.ts")).mockFetch(path, init)
      : isDemo()
        ? await (await import("./demo.ts")).demoFetch(path, init)
        : await fetch(path, init);
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError("NETWORK", "서버에 연결할 수 없습니다. 잠시 뒤 다시 시도해 주세요.");
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const e = body?.error;
    throw new ApiError(e?.code ?? "HTTP_ERROR", e?.message ?? `요청이 실패했습니다 (${res.status}).`, e?.hint ?? null, res.status);
  }
  return body as T;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  createProject: (url: string) => request<ProjectCreated>("/api/projects", json({ url })),
  uploadProject: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ProjectCreated>("/api/projects/upload", { method: "POST", body: form });
  },
  getProject: (id: string) => request<Project>(`/api/projects/${id}`),
  startDiagnosis: (id: string, locked: string[] = []) => request<JobRef>(`/api/projects/${id}/diagnose`, json({ locked })),
  getDiagnosis: (id: string) => request<Diagnosis>(`/api/projects/${id}/diagnosis`),
  /** url은 스냅샷의 files.styles. 24시간 뒤에는 410 EXPIRED */
  getStyles: (url: string) => request<StyleTree>(url),
  /** 참고 디자인 DNA 추출 작업. 끝나면 job.result.style_dna_id */
  startReferenceUrl: (id: string, url: string) => request<JobRef>(`/api/projects/${id}/reference`, json({ url })),
  startReferenceShots: (id: string, files: File[]) => {
    const form = new FormData();
    for (const f of files) form.append("files", f);
    return request<JobRef>(`/api/projects/${id}/reference/screenshots`, { method: "POST", body: form });
  },
  getStyleDna: (dnaId: string) => request<StyleDnaOut>(`/api/style-dnas/${dnaId}`),
  /** 보낸 필드만 바뀐다. confirmed: true면 확정 */
  patchStyleDna: (dnaId: string, patch: StyleDnaPatch) =>
    request<StyleDnaOut>(`/api/style-dnas/${dnaId}`, { ...json(patch), method: "PATCH" }),
  /** 프리셋 6종과 이 프로젝트 원본 기준 추천 순위 */
  getPresets: (id: string) => request<PresetsOut>(`/api/presets?project_id=${id}`),
  /** 3안 생성 작업. 끝나면 listRestyles(selection_id) */
  startRestyle: (id: string, selection: Selection) => request<RestyleStarted>(`/api/projects/${id}/restyles`, json(selection)),
  /** 보존 검증을 통과한(visible) 안만 */
  listRestyles: (selectionId: string) => request<RestyleList>(`/api/selections/${selectionId}/restyles`),
  getRestyle: (restyleId: string) => request<Restyle>(`/api/restyles/${restyleId}`),
  /** url은 서버가 준 job.url (/api/jobs/{id}) */
  getJob: (url: string, signal?: AbortSignal) => request<Job>(url, { signal }),
};

/** 내보내기 zip 주소 (a 태그 download로 받는다). 목업·데모에서는 public/mock·public/demo의 예시 묶음 */
export const exportUrl = (restyleId: string) =>
  MOCK ? "/mock/export.zip" : isDemo() ? demoExportUrl(restyleId) : `/api/restyles/${restyleId}/export`;

const TERMINAL = new Set(["finished", "failed", "stopped", "canceled"]);

/**
 * 작업이 끝날 때까지 폴링한다. finished면 그 작업을, 실패면 job.error를 ApiError로 던진다.
 * 서버에 잠깐 닿지 않는 건 3번까지 다시 시도한다.
 */
export async function pollJob(
  url: string,
  { onUpdate, signal, intervalMs = 1000 }: { onUpdate?: (job: Job) => void; signal?: AbortSignal; intervalMs?: number } = {},
): Promise<Job> {
  let misses = 0;
  for (;;) {
    signal?.throwIfAborted();
    try {
      const job = await api.getJob(url, signal);
      misses = 0;
      onUpdate?.(job);
      if (job.status === "finished") return job;
      if (TERMINAL.has(job.status)) {
        const e = job.error;
        throw new ApiError(e?.code ?? "JOB_FAILED", e?.message ?? "작업이 실패했습니다.", e?.hint ?? null);
      }
    } catch (e) {
      if (!(e instanceof ApiError && e.code === "NETWORK" && ++misses <= 3)) throw e;
    }
    await new Promise<void>((resolve, reject) => {
      const t = setTimeout(resolve, intervalMs);
      signal?.addEventListener("abort", () => (clearTimeout(t), reject(signal.reason)), { once: true });
    });
  }
}

export const isAbort = (e: unknown) => e instanceof DOMException && e.name === "AbortError";
