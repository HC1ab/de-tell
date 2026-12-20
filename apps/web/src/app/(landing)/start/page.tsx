"use client";

import { useRouter } from "next/navigation";
import { useRef, useState, useSyncExternalStore } from "react";
import { api, type ProjectCreated } from "@/lib/api.ts";
import { DEMO_URL, isDemo, setDemo, subscribeDemo } from "@/lib/demo.ts";
import { missingKey } from "@/lib/diagnosis.ts";
import { checkZip, normalizeUrl } from "@/lib/input.ts";
import { useJob } from "@/lib/use-job.ts";
import { Button, ErrorBox, inputClass, JobProgress } from "@/components/ui";
import { FileDrop } from "@/components/file-drop";

const PHASES = { collect: "1/2 페이지 수집", diagnose: "2/2 AI 티 진단" } as const;

// 입력 화면 (#19, FR-01·FR-02): URL 또는 zip → 수집 → 진단 → 진단 화면
export default function InputPage() {
  const router = useRouter();
  const { job, error, running, run, wait } = useJob();
  const [phase, setPhase] = useState<keyof typeof PHASES>("collect");
  const [source, setSource] = useState<"url" | "zip">("url");
  const [urlError, setUrlError] = useState<string | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const zipInput = useRef<HTMLInputElement>(null);
  const urlInput = useRef<HTMLInputElement>(null);
  const demo = useSyncExternalStore(subscribeDemo, isDemo, () => false);

  // 이스터에그: 시연용 데모 모드. 켜면 미리 뽑아 둔 운세클릭 결과로 전체 흐름을 보여 준다 (lib/demo.ts)
  const toggleDemo = () => {
    setDemo(!demo);
    if (urlInput.current) urlInput.current.value = demo ? "" : DEMO_URL;
  };

  const start = (from: "url" | "zip", create: () => Promise<ProjectCreated>) => {
    setSource(from);
    setPhase("collect");
    run(async () => {
      const { project, job } = await create();
      const collected = await wait(job.url);
      // zip에 없어 못 불러온 파일은 진단 화면에서 알린다 (collect_zip_project 결과)
      const missing = collected.result?.missing_files;
      if (Array.isArray(missing) && missing.length) sessionStorage.setItem(missingKey(project.id), JSON.stringify(missing));
      setPhase("diagnose");
      const diagnose = await api.startDiagnosis(project.id);
      await wait(diagnose.url);
      router.push(`/projects/${project.id}/diagnosis`);
    });
  };

  const submitUrl = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const r = normalizeUrl(String(new FormData(e.currentTarget).get("url") ?? ""));
    if ("error" in r) {
      setUrlError(r.error);
      return;
    }
    setUrlError(null);
    setFileName(null);
    start("url", () => api.createProject(r.url));
  };

  const submitZip = (file: File) => {
    setFileName(file.name);
    start("zip", () => api.uploadProject(file));
  };

  return (
    <main id="main" className="relative min-h-svh overflow-hidden">
      <div className="relative grid min-h-svh gap-12 px-[var(--gutter)] pb-[6vh] pt-[clamp(110px,10vw,190px)] lg:grid-cols-[minmax(0,1fr)_clamp(26rem,30vw,46rem)] lg:gap-[4vw]">
        <div className="flex flex-col">
          <h1 className="text-[clamp(2.6rem,5.87vw,10rem)] font-normal leading-[0.95] tracking-[-0.04em]">
            AI로 만든 티,
            <br />
            스타일만 덜어냅니다
          </h1>
          <p className="mt-[2.2vh] max-w-[52ch] text-[clamp(13px,0.73vw,19px)] leading-relaxed text-[#fafafa]/55">
            배치와 문구는 그대로 두고, AI 도구의 기본값처럼 보이는 색·글꼴·모양만 골라 고칩니다. 먼저 지금 사이트에 그런 흔적이 얼마나
            있는지 진단합니다.
          </p>
          <ul className="mt-auto space-y-2 pt-[6vh] text-[clamp(11px,0.62vw,15px)] tracking-[0.04em] text-[#fafafa]/55">
            <li>로그인이 필요한 페이지는 수집하지 않습니다. 이럴 땐 HTML 파일을 zip으로 올려 주세요.</li>
            <li>수집한 원본(스크린샷·HTML)은 24시간 뒤 자동으로 삭제됩니다.</li>
            <li>
              <button
                type="button"
                onClick={toggleDemo}
                aria-pressed={demo}
                className={`font-mono transition-opacity ${demo ? "opacity-100" : "opacity-30 hover:opacity-70"}`}
              >
                {demo ? "debug ● 시연 모드 (다시 누르면 꺼짐)" : "build 2026.12 · debug"}
              </button>
            </li>
          </ul>
        </div>

        <div className="space-y-7 self-center border-l border-white/20 pl-[var(--cell)] text-[clamp(14px,0.8vw,19px)]">
        <form onSubmit={submitUrl} noValidate className="space-y-2">
          <label htmlFor="url" className="block text-sm font-medium">
            사이트 주소
          </label>
          <input
            ref={urlInput}
            id="url"
            name="url"
            type="text"
            inputMode="url"
            autoComplete="url"
            placeholder="https://example.com"
            disabled={running}
            aria-invalid={!!urlError}
            aria-describedby="url-error"
            onChange={() => urlError && setUrlError(null)}
            className={`${inputClass} w-full`}
          />
          <p id="url-error" role="alert" className="text-sm text-danger empty:hidden">
            {urlError}
          </p>
          <Button type="submit" disabled={running} className="w-full">
            {running && source === "url" ? "진행 중…" : "진단 시작"}
          </Button>
        </form>

        <div className="flex items-center gap-3 text-xs text-ink/70" aria-hidden>
          <span className="h-px flex-1 bg-line" />
          또는
          <span className="h-px flex-1 bg-line" />
        </div>

        <section aria-labelledby="zip-title" className="space-y-2">
          <h2 id="zip-title" className="text-sm font-medium">
            HTML 파일 올리기
          </h2>
          <FileDrop
            title="zip 파일을 끌어다 놓거나 눌러서 고르세요"
            help="HTML·CSS를 담은 zip, 20MB까지. index.html이 있으면 그 페이지를 씁니다."
            accept=".zip,application/zip"
            disabled={running}
            check={([f]) => checkZip(f)}
            onFiles={([f]) => submitZip(f)}
            inputRef={zipInput}
          />
          {fileName && <p className="text-sm text-ink/70">올린 파일: {fileName}</p>}
        </section>

        {running && (
          <div className="space-y-2">
            <p className="text-sm font-medium">{PHASES[phase]}</p>
            <JobProgress job={job} />
          </div>
        )}
        {error && (
          <ErrorBox error={error}>
            {/* URL 수집이 막히면 서버가 hint로 zip 업로드를 권한다 (FR-01 수용 기준) */}
            {source === "url" && phase === "collect" && error.hint && (
              <Button variant="secondary" onClick={() => zipInput.current?.click()}>
                zip 파일 올리기
              </Button>
            )}
          </ErrorBox>
        )}
        </div>
      </div>
    </main>
  );
}
